"""Request IDs, one log line per request, and the health endpoints load balancers probe.

/health  liveness: the process answers. Restart the container if this fails.
/ready   readiness: the database (and Redis, when it holds the rate limits) answer. Take the
         instance out of the load balancer while this returns 503; do not restart it.
"""

import asyncio
import logging
import re
import time
import traceback
import uuid
from collections.abc import Awaitable

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.rate_limit import limiter
from app.application.errors import record_error
from app.core.config import settings
from app.core.logging import request_id
from app.db.session import engine

logger = logging.getLogger("app.request")

HEALTH_PATHS = frozenset({"/health", "/ready"})
# A request ID from the load balancer or the web app is kept if it looks like one.
_VALID_ID = re.compile(r"[A-Za-z0-9._:-]{8,128}")


def route_template(scope: Scope) -> str | None:
    """The matched route with its placeholders, e.g. /api/v1/gigs/{gig_id}, so logs can be grouped
    per endpoint. Routers are nested, so the matched route knows only its own part of the path;
    the rest is the prefix before it."""
    route = scope.get("route")
    template = getattr(route, "path", None)
    if not isinstance(template, str):
        return None
    params = {key: str(value) for key, value in scope.get("path_params", {}).items()}
    try:
        filled = template.format(**params)
    except (KeyError, IndexError, ValueError):
        return None
    path: str = scope["path"]
    return path[: len(path) - len(filled)] + template if path.endswith(filled) else None


def _describe(exc: Exception) -> str:
    frames = traceback.extract_tb(exc.__traceback__)
    ours = [f for f in frames if "/app/" in f.filename and "site-packages" not in f.filename]
    frame = (ours or frames)[-1]
    return f"{type(exc).__name__} in {frame.name} ({frame.filename.rsplit('/', 1)[-1]}:{frame.lineno})"


class RequestContextMiddleware:
    """Gives every request an ID (X-Request-ID, kept from upstream when valid), returns it in the
    response, and logs the request with its route, status, duration and client address. The
    query string is not logged: links in emails carry tokens there."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = Headers(scope=scope).get("x-request-id")
        rid = incoming if incoming and _VALID_ID.fullmatch(incoming) else uuid.uuid4().hex
        # Not reset afterwards: each request runs in its own task, and uvicorn's report of an
        # unhandled error, written after this returns, should still carry the ID.
        request_id.set(rid)
        status = 500
        started = time.perf_counter()

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = rid
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception as exc:
            where = f"{scope['method']} {route_template(scope) or scope['path']}"
            # The type and place, not the message: that can quote what the user sent.
            await record_error("api", _describe(exc), where, rid)
            raise
        finally:
            if scope["path"] not in HEALTH_PATHS or status != 200:
                client = scope.get("client")
                logger.log(
                    logging.ERROR if status >= 500 else logging.INFO,
                    "%s %s %s",
                    scope["method"],
                    scope["path"],
                    status,
                    extra={
                        "method": scope["method"],
                        "path": scope["path"],
                        "route": route_template(scope),
                        "status": status,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                        "client": client[0] if client else None,
                        "host": Headers(scope=scope).get("host"),
                    },
                )


class HostCheckMiddleware(TrustedHostMiddleware):
    """TrustedHostMiddleware, except for the health endpoints: load balancers and container
    health checks call them by IP address or localhost, not by the public host name."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] in HEALTH_PATHS:
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy", "service": "usta-marketplace-api", "release": settings.RELEASE}


async def _check(name: str, probe: Awaitable[object]) -> tuple[str, bool]:
    try:
        async with asyncio.timeout(3):
            await probe
        return name, True
    except Exception:
        logger.warning("Readiness check failed: %s", name, exc_info=True)
        return name, False


async def _database() -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


@router.get("/ready")
async def ready() -> JSONResponse:
    probes = [_check("database", _database())]
    if settings.RATE_LIMIT_BACKEND == "redis":
        probes.append(_check("redis", limiter.ping()))
    results = dict(await asyncio.gather(*probes))
    ok = all(results.values())
    checks = {name: "ok" if passed else "failed" for name, passed in results.items()}
    return JSONResponse(
        {"status": "ready" if ok else "unavailable", "checks": checks}, status_code=200 if ok else 503
    )

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.api import observability
from app.api.jobs_on_traffic import JobsOnTrafficMiddleware
from app.api.observability import HostCheckMiddleware, RequestContextMiddleware
from app.api.v1.api import api_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.sentry import init_sentry
from app.db.session import engine
from app.infrastructure.storage import CACHE_CONTROL

configure_logging(settings.log_format, settings.LOG_LEVEL)
init_sentry()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The schema is managed by Alembic (`alembic upgrade head`), never created here.
    yield
    await engine.dispose()


docs = settings.docs_enabled
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Usta Marketplace API",
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if docs else None,
    docs_url="/docs" if docs else None,
    redoc_url="/redoc" if docs else None,
    lifespan=lifespan,
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
# The API returns JSON only. The Swagger UI pages need scripts from a CDN, so they are exempt.
API_CSP = "default-src 'none'; frame-ancestors 'none'"
DOCS_PATHS = ("/docs", "/redoc")
MEDIA_PATH = f"{settings.API_V1_STR}/media/images"


@app.middleware("http")
async def security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if not request.url.path.startswith(DOCS_PATHS):
        response.headers.setdefault("Content-Security-Policy", API_CSP)
    if settings.is_deployed:
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    if request.url.path.startswith(f"{settings.API_V1_STR}/auth"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif request.url.path.startswith(MEDIA_PATH) and response.status_code == 200:
        response.headers["Cache-Control"] = CACHE_CONTROL
    return response


if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        # AnyHttpUrl adds a trailing slash; browsers send the Origin header without one.
        allow_origins=[str(origin).rstrip("/") for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

# Reject requests for host names this API does not serve (health checks excepted).
app.add_middleware(HostCheckMiddleware, allowed_hosts=list(settings.ALLOWED_HOSTS))
# Request ID and one log line per request, including those rejected above.
app.add_middleware(RequestContextMiddleware)
# Added last so it runs first: take the client address from X-Forwarded-For, but only when the
# request comes from a trusted proxy (the web app's /api/v1 rewrite, the load balancer). Rate
# limits and logs then see the user, not the proxy.
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=list(settings.TRUSTED_PROXIES))
# After an answer is sent, run background jobs that are due, where no worker process can.
if settings.JOBS_ON_TRAFFIC_SECONDS:
    app.add_middleware(JobsOnTrafficMiddleware, every_seconds=settings.JOBS_ON_TRAFFIC_SECONDS)

app.include_router(api_router, prefix=settings.API_V1_STR)
app.include_router(observability.router)

# Uploaded files, when they are kept on this server's disk (MEDIA_STORAGE=local). With "s3" the
# bucket or CDN serves them. Mounted after the routers, so POST /media/images still reaches the API.
if settings.MEDIA_STORAGE == "local":
    Path(settings.MEDIA_DIR).mkdir(parents=True, exist_ok=True)
    app.mount(f"{settings.API_V1_STR}/media", StaticFiles(directory=settings.MEDIA_DIR), name="media")

"""Fixed-window rate limiting as FastAPI dependencies.

Three backends: in-process memory (one worker, development, tests), and Redis or Postgres, which
share the counters between processes and machines (the settings validator asks for one of them in
staging and production).
Clients are keyed by IP for anonymous endpoints and by user id for authenticated ones. Behind
proxies, request.client is the real client only if TRUSTED_PROXIES lists them (main.py).
"""

import hashlib
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Protocol

from fastapi import HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import CurrentUser
from app.core.config import settings
from app.db.session import engine
from app.domain.operations import RateLimitWindow


class Limiter(Protocol):
    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        """Count one hit; return (hits in the current window, seconds until it resets)."""
        ...

    async def count(self, key: str, window_seconds: int) -> int:
        """Hits in the current window, without adding one."""
        ...

    async def reset(self) -> None: ...

    async def ping(self) -> None:
        """Raise if the backend is unreachable (for /ready)."""
        ...


class MemoryLimiter:
    def __init__(self) -> None:
        self._windows: dict[str, tuple[int, int]] = {}

    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        now = int(time.time())
        window = now // window_seconds
        bucket = f"{key}:{window}"
        count = self._windows.get(bucket, (0, 0))[0] + 1
        self._windows[bucket] = (count, (window + 1) * window_seconds)
        if len(self._windows) > 10_000:  # drop expired windows now and then
            self._windows = {k: v for k, v in self._windows.items() if v[1] > now}
        return count, (window + 1) * window_seconds - now

    async def count(self, key: str, window_seconds: int) -> int:
        return self._windows.get(f"{key}:{int(time.time()) // window_seconds}", (0, 0))[0]

    async def reset(self) -> None:
        self._windows.clear()

    async def ping(self) -> None:
        return None


class RedisLimiter:
    def __init__(self, url: str) -> None:
        from redis.asyncio import Redis

        # Short timeouts: a stuck Redis should fail requests quickly, not hang them.
        self._redis = Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)

    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        now = int(time.time())
        window = now // window_seconds
        bucket = f"ratelimit:{key}:{window}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(bucket)
            pipe.expire(bucket, window_seconds)
            count, _ = await pipe.execute()
        return int(count), (window + 1) * window_seconds - now

    async def count(self, key: str, window_seconds: int) -> int:
        hits = await self._redis.get(f"ratelimit:{key}:{int(time.time()) // window_seconds}")
        return int(hits or 0)

    async def reset(self) -> None:
        keys = [k async for k in self._redis.scan_iter("ratelimit:*")]
        if keys:
            await self._redis.delete(*keys)

    async def ping(self) -> None:
        await self._redis.ping()


class PostgresLimiter:
    """Counters in the database, for hosts without Redis. Each hit is one short transaction of its
    own, so it counts even when the request fails and rolls back."""

    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        now = int(time.time())
        ends = (now // window_seconds + 1) * window_seconds
        insert_hit = insert(RateLimitWindow).values(
            bucket=self._bucket(key, window_seconds, now),
            hits=1,
            expires_at=datetime.fromtimestamp(ends, UTC),
        )
        async with engine.begin() as conn:
            hits = await conn.scalar(
                insert_hit.on_conflict_do_update(
                    index_elements=[RateLimitWindow.bucket], set_={"hits": RateLimitWindow.hits + 1}
                ).returning(RateLimitWindow.hits)
            )
        return int(hits or 0), ends - now

    async def count(self, key: str, window_seconds: int) -> int:
        bucket = self._bucket(key, window_seconds, int(time.time()))
        async with engine.connect() as conn:
            hits = await conn.scalar(select(RateLimitWindow.hits).where(RateLimitWindow.bucket == bucket))
        return int(hits or 0)

    async def reset(self) -> None:
        async with engine.begin() as conn:
            await conn.execute(delete(RateLimitWindow))

    async def ping(self) -> None:
        async with engine.connect() as conn:
            await conn.execute(select(1))

    @staticmethod
    def _bucket(key: str, window_seconds: int, now: int) -> str:
        return f"{key}:{now // window_seconds}"


def _make_limiter() -> Limiter:
    if settings.RATE_LIMIT_BACKEND == "redis":
        return RedisLimiter(settings.REDIS_URL)
    if settings.RATE_LIMIT_BACKEND == "postgres":
        return PostgresLimiter()
    return MemoryLimiter()


limiter: Limiter = _make_limiter()


def too_many_requests(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many requests, try again later",
        headers={"Retry-After": str(max(retry_after, 1))},
    )


async def _check(key: str, limit: int, window_seconds: int) -> None:
    if not settings.RATE_LIMIT_ENABLED:
        return
    count, retry_after = await limiter.hit(key, window_seconds)
    if count > limit:
        raise too_many_requests(retry_after)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, *, limit: int, window_seconds: int) -> Callable[[Request], Awaitable[None]]:
    """Limit per client IP."""

    async def dependency(request: Request) -> None:
        await _check(f"{name}:ip:{client_ip(request)}", limit, window_seconds)

    return dependency


# Wrong passwords for one account, in 15 minutes: from one address, and from everywhere. The
# second is higher so that a stranger cannot easily lock someone out of their account.
FAILED_LOGIN_WINDOW = 900
FAILED_LOGINS_PER_ADDRESS = 10
FAILED_LOGINS_PER_ACCOUNT = 50


def _failed_login_keys(request: Request, email: str) -> list[tuple[str, int]]:
    # Hashed: the counters should not become a list of email addresses.
    account = hashlib.sha256(email.strip().lower().encode()).hexdigest()[:32]
    return [
        (f"login-failed:{account}:{client_ip(request)}", FAILED_LOGINS_PER_ADDRESS),
        (f"login-failed:{account}", FAILED_LOGINS_PER_ACCOUNT),
    ]


async def check_failed_logins(request: Request, email: str) -> None:
    """429 once an account has had too many wrong passwords. Same for emails without an account."""
    if not settings.RATE_LIMIT_ENABLED:
        return
    for key, limit in _failed_login_keys(request, email):
        if await limiter.count(key, FAILED_LOGIN_WINDOW) >= limit:
            raise too_many_requests(FAILED_LOGIN_WINDOW - int(time.time()) % FAILED_LOGIN_WINDOW)


async def count_failed_login(request: Request, email: str) -> None:
    if settings.RATE_LIMIT_ENABLED:
        for key, _ in _failed_login_keys(request, email):
            await limiter.hit(key, FAILED_LOGIN_WINDOW)


def user_rate_limit(name: str, *, limit: int, window_seconds: int) -> Callable[..., Awaitable[None]]:
    """Limit per authenticated user."""

    async def dependency(current_user: CurrentUser) -> None:
        await _check(f"{name}:user:{current_user.id}", limit, window_seconds)

    return dependency

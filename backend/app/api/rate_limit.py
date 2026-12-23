"""Fixed-window rate limiting as FastAPI dependencies.

Two backends: in-process memory (one worker, development, tests) and Redis (shared between
workers and machines; required in staging and production by the settings validator).
Clients are keyed by IP for anonymous endpoints and by user id for authenticated ones. Behind
proxies, request.client is the real client only if TRUSTED_PROXIES lists them (main.py).
"""

import time
from collections.abc import Awaitable, Callable
from typing import Protocol

from fastapi import HTTPException, Request, status

from app.api.deps import CurrentUser
from app.core.config import settings


class Limiter(Protocol):
    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        """Count one hit; return (hits in the current window, seconds until it resets)."""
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

    async def reset(self) -> None:
        keys = [k async for k in self._redis.scan_iter("ratelimit:*")]
        if keys:
            await self._redis.delete(*keys)

    async def ping(self) -> None:
        await self._redis.ping()


limiter: Limiter = (
    RedisLimiter(settings.REDIS_URL) if settings.RATE_LIMIT_BACKEND == "redis" else MemoryLimiter()
)


async def _check(key: str, limit: int, window_seconds: int) -> None:
    if not settings.RATE_LIMIT_ENABLED:
        return
    count, retry_after = await limiter.hit(key, window_seconds)
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests, try again later",
            headers={"Retry-After": str(max(retry_after, 1))},
        )


def rate_limit(name: str, *, limit: int, window_seconds: int) -> Callable[[Request], Awaitable[None]]:
    """Limit per client IP."""

    async def dependency(request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        await _check(f"{name}:ip:{ip}", limit, window_seconds)

    return dependency


def user_rate_limit(name: str, *, limit: int, window_seconds: int) -> Callable[..., Awaitable[None]]:
    """Limit per authenticated user."""

    async def dependency(current_user: CurrentUser) -> None:
        await _check(f"{name}:user:{current_user.id}", limit, window_seconds)

    return dependency

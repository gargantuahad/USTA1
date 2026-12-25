"""Background jobs without a worker process.

On hosts that run the API only while it answers requests (Vercel's functions), nothing can sit in
a loop like app/worker.py does. Instead a request that has just been answered runs whatever is
due. The visitor does not wait: the response is already sent. A daily call to
/api/v1/internal/jobs covers days without visitors.
"""

import time

from starlette.types import ASGIApp, Receive, Scope, Send

from app.worker import run_due_jobs


class JobsOnTrafficMiddleware:
    def __init__(self, app: ASGIApp, every_seconds: int) -> None:
        self.app = app
        self.every_seconds = every_seconds
        self._next_look = 0.0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.app(scope, receive, send)
        if scope["type"] != "http" or time.monotonic() < self._next_look:
            return
        self._next_look = time.monotonic() + self.every_seconds
        await run_due_jobs()

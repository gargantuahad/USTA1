"""Error reporting to Sentry for the API and the worker. Off unless SENTRY_DSN is set.

Personal data stays out of the reports: no user identity or IP address, cookies, request
bodies, query strings (email links carry tokens there), headers beyond a short allowlist, or
local variables (frames hold the raw request, cookies and Authorization header included, which
Sentry's name-based scrubbing misses; tests/test_sentry.py checks this).
Each report is tagged with the request ID, so it can be matched to the log lines.
"""

from typing import Any

from app.core.config import settings
from app.core.logging import request_id

DATA_COLLECTION: Any = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "stack_frame_variables": False,
    "http_headers": {
        "request": {"mode": "allowlist", "terms": ["user-agent", "content-type", "x-request-id"]},
    },
}


def tag_request_id(event: Any, hint: Any) -> Any:
    rid = request_id.get()
    if rid:
        event.setdefault("tags", {})["request_id"] = rid
    return event


def init_sentry(**options: Any) -> bool:
    if not settings.SENTRY_DSN:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.logging import ignore_logger

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=settings.RELEASE,
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        data_collection=DATA_COLLECTION,
        before_send=tag_request_id,
        **options,
    )
    # A server error is reported once, as the exception, not again as its request log line.
    ignore_logger("app.request")
    return True

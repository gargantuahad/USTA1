"""Error reports: off without a DSN; with one, tagged with the request ID and free of personal data."""

from typing import Any, ClassVar

import pytest
import sentry_sdk
from httpx import AsyncClient
from sentry_sdk.transport import Transport

from app.core import sentry
from app.core.config import settings
from app.core.logging import request_id


class Captured(Transport):
    events: ClassVar[list[Any]] = []

    def capture_envelope(self, envelope: Any) -> None:
        for item in envelope.items:
            if item.type == "event":
                Captured.events.append(item.payload.json)


def test_off_without_a_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SENTRY_DSN", None)
    assert sentry.init_sentry() is False


@pytest.fixture
def reports(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(settings, "SENTRY_DSN", "https://public@sentry.invalid/1")
    Captured.events = []
    assert sentry.init_sentry(transport=Captured)
    yield Captured.events
    sentry_sdk.get_client().close()
    sentry_sdk.init(dsn=None)


def test_reports_carry_the_request_id(reports: list[Any]) -> None:
    token = request_id.set("req-12345678")
    try:
        sentry_sdk.capture_message("boom")
    finally:
        request_id.reset(token)
    sentry_sdk.flush()
    [event] = reports
    assert event["tags"]["request_id"] == "req-12345678"
    assert event["release"] == settings.RELEASE


async def test_reports_leave_out_cookies_bodies_and_queries(reports: list[Any], client: AsyncClient) -> None:
    from main import app

    async def fail() -> None:
        raise RuntimeError("test failure")

    app.add_api_route("/__fail", fail, methods=["POST"])
    try:
        with pytest.raises(RuntimeError):
            await client.post(
                "/__fail?token=secret-query",
                headers={"Cookie": "refresh_token=secret-cookie", "Authorization": "Bearer secret-header"},
                json={"password": "secret-body"},
            )
    finally:
        app.router.routes.pop()
    sentry_sdk.flush()
    assert reports, "the failure was not reported"
    text = repr(reports)
    for secret in ("secret-query", "secret-cookie", "secret-header", "secret-body"):
        assert secret not in text

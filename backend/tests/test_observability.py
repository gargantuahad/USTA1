"""Request IDs, request logs, JSON log lines and the health endpoints."""

import json
import logging

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import observability
from app.api.observability import HostCheckMiddleware
from app.core.config import settings
from app.core.logging import JsonFormatter, RequestIdFilter, request_id

API = settings.API_V1_STR


async def test_every_response_carries_a_request_id(client: AsyncClient) -> None:
    first = await client.get(f"{API}/categories")
    second = await client.get(f"{API}/categories")
    assert len(first.headers["x-request-id"]) == 32
    assert first.headers["x-request-id"] != second.headers["x-request-id"]


async def test_a_valid_upstream_request_id_is_kept(client: AsyncClient) -> None:
    kept = await client.get(f"{API}/categories", headers={"X-Request-ID": "lb-1234abcd"})
    assert kept.headers["x-request-id"] == "lb-1234abcd"
    replaced = await client.get(f"{API}/categories", headers={"X-Request-ID": "<script>\n"})
    assert replaced.headers["x-request-id"] != "<script>\n"


async def test_requests_are_logged_with_route_and_without_the_query(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.request"):
        response = await client.get(f"{API}/gigs/999999?token=secret-value")
    assert response.status_code == 404
    [record] = [r for r in caplog.records if r.name == "app.request"]
    assert record.route == f"{API}/gigs/{{gig_id}}"  # type: ignore[attr-defined]
    assert record.status == 404  # type: ignore[attr-defined]
    assert "secret-value" not in record.getMessage()
    assert "secret-value" not in json.dumps({k: str(v) for k, v in vars(record).items()})


async def test_health_checks_are_not_logged(client: AsyncClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.request"):
        await client.get("/health")
        await client.get("/ready")
    assert not [r for r in caplog.records if r.name == "app.request"]


def test_json_log_lines_carry_the_request_id_and_extra_fields() -> None:
    token = request_id.set("abc12345")
    try:
        record = logging.LogRecord("app.test", logging.INFO, __file__, 1, "paid %s", ("order 7",), None)
        record.order_id = 7
        RequestIdFilter().filter(record)
    finally:
        request_id.reset(token)
    line = json.loads(JsonFormatter().format(record))
    assert line["message"] == "paid order 7"
    assert line["level"] == "info"
    assert line["request_id"] == "abc12345"
    assert line["order_id"] == 7


async def test_ready_checks_the_database(client: AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}


async def test_ready_fails_when_the_database_is_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down() -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr(observability, "_database", down)
    response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "failed"


async def test_health_checks_skip_the_host_check() -> None:
    app = FastAPI()
    app.include_router(observability.router)
    app.add_api_route("/other", lambda: {"ok": True})
    app.add_middleware(HostCheckMiddleware, allowed_hosts=["usta.kg"])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://10.0.0.5:8000") as c:
        assert (await c.get("/health")).status_code == 200
        assert (await c.get("/other")).status_code == 400

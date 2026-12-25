"""Notifications, favorites, input validation, security headers and deploy-time settings."""

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings, settings
from tests.conftest import GIG_PAYLOAD, Market, place_order

API = settings.API_V1_STR


async def test_notifications(client: AsyncClient, market: Market) -> None:
    await place_order(client, market, None)
    await place_order(client, market, None)
    inbox = await client.get(f"{API}/notifications", headers=market.h["seller"])
    assert inbox.status_code == 200
    body = inbox.json()
    assert body["unread_count"] >= 2
    new_orders = [n for n in body["items"] if n["type"] == "new_order"]
    assert len(new_orders) == 2 and new_orders[0]["action_url"].startswith("/orders/")

    first = new_orders[0]["id"]
    read = await client.post(f"{API}/notifications/{first}/read", headers=market.h["seller"])
    assert read.json()["is_read"] is True and read.json()["read_at"] is not None
    unread = await client.get(
        f"{API}/notifications", params={"unread_only": True}, headers=market.h["seller"]
    )
    assert first not in [n["id"] for n in unread.json()["items"]]
    assert unread.json()["unread_count"] == body["unread_count"] - 1

    marked = await client.post(f"{API}/notifications/read-all", headers=market.h["seller"])
    assert marked.json()["marked_read"] == body["unread_count"] - 1
    assert (await client.get(f"{API}/notifications", headers=market.h["seller"])).json()["unread_count"] == 0


async def test_favorites(client: AsyncClient, market: Market) -> None:
    gig_id = market.gig["id"]
    for _ in range(2):  # saving twice is fine
        assert (await client.put(f"{API}/favorites/{gig_id}", headers=market.h["buyer"])).status_code == 204
    saved = await client.get(f"{API}/favorites", headers=market.h["buyer"])
    assert [g["id"] for g in saved.json()["items"]] == [gig_id]
    assert (await client.get(f"{API}/favorites", headers=market.h["other"])).json()["total"] == 0

    # Paused gigs drop out of the list but stay saved.
    await client.patch(f"{API}/gigs/{gig_id}/status", json={"status": "paused"}, headers=market.h["seller"])
    assert (await client.get(f"{API}/favorites", headers=market.h["buyer"])).json()["total"] == 0
    assert (await client.put(f"{API}/favorites/{gig_id}", headers=market.h["other"])).status_code == 404
    await client.patch(f"{API}/gigs/{gig_id}/status", json={"status": "active"}, headers=market.h["seller"])
    assert (await client.get(f"{API}/favorites", headers=market.h["buyer"])).json()["total"] == 1

    assert (await client.delete(f"{API}/favorites/{gig_id}", headers=market.h["buyer"])).status_code == 204
    assert (await client.get(f"{API}/favorites", headers=market.h["buyer"])).json()["total"] == 0


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "data:image/png;base64,AAAA",
        "http://cdn.example.com/a.png",
        "https://user:pass@cdn.example.com/a.png",
        "//cdn.example.com/a.png",
        "https://" + "a" * 500 + ".com",
    ],
)
async def test_media_urls_are_validated(client: AsyncClient, market: Market, url: str) -> None:
    response = await client.post(
        f"{API}/gigs",
        json={**GIG_PAYLOAD, "category_id": market.category["id"], "images": [url]},
        headers=market.h["seller"],
    )
    assert response.status_code == 422, url


async def test_media_hosts_can_be_restricted(
    client: AsyncClient, market: Market, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "MEDIA_ALLOWED_HOSTS", ["cdn.usta.kg"])
    profile = f"{API}/users/me/profile"
    ok = await client.patch(
        profile, json={"avatar_url": "https://img.cdn.usta.kg/me.png"}, headers=market.h["buyer"]
    )
    assert ok.status_code == 200, ok.text
    for bad in ("https://cdn.example.com/me.png", "https://cdn.usta.kg.evil.com/me.png"):
        rejected = await client.patch(profile, json={"avatar_url": bad}, headers=market.h["buyer"])
        assert rejected.status_code == 422, bad


async def test_prices_are_in_the_platform_currency(client: AsyncClient, market: Market) -> None:
    package = GIG_PAYLOAD["packages"][0]
    payload = {
        **GIG_PAYLOAD,
        "category_id": market.category["id"],
        "packages": [{**package, "currency": "USD"}],
    }
    response = await client.post(f"{API}/gigs", json=payload, headers=market.h["seller"])
    assert response.status_code == 422
    assert f"Prices must be in {settings.CURRENCY}" in response.text

    payload["packages"] = [package]
    created = await client.post(f"{API}/gigs", json=payload, headers=market.h["seller"])
    assert created.status_code == 201, created.text
    assert {p["currency"] for p in created.json()["packages"]} == {settings.CURRENCY}


async def test_list_fields_are_bounded(client: AsyncClient, market: Market) -> None:
    too_many = {**GIG_PAYLOAD, "category_id": market.category["id"], "tags": [f"t{i}" for i in range(11)]}
    assert (await client.post(f"{API}/gigs", json=too_many, headers=market.h["seller"])).status_code == 422
    long_tag = {**GIG_PAYLOAD, "category_id": market.category["id"], "tags": ["x" * 51]}
    assert (await client.post(f"{API}/gigs", json=long_tag, headers=market.h["seller"])).status_code == 422


async def test_security_headers(client: AsyncClient) -> None:
    response = await client.get(f"{API}/categories")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    auth = await client.post(f"{API}/auth/forgot-password", json={"email": "a@example.com"})
    assert auth.headers["cache-control"] == "no-store"


def _deployed(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "ENVIRONMENT": "staging",
        "PAYMENT_WEBHOOK_SECRET": "w" * 40,
        "SECRET_KEY": "s" * 40,
        "POSTGRES_PASSWORD": "a-real-database-password",
        "ALLOWED_HOSTS": "api.usta.kg",
        "RATE_LIMIT_BACKEND": "redis",
        "SMTP_HOST": "smtp.example.com",
        "FRONTEND_URL": "https://usta.kg",
    }
    values.update(overrides)
    return Settings.model_validate(values)


def test_production_settings_are_checked() -> None:
    good = _deployed()
    assert good.is_deployed and not good.docs_enabled
    assert good.allowed_hosts == ["api.usta.kg"]
    # Vercel's scheduler calls a release by its own address.
    on_vercel = _deployed(VERCEL_URL="usta-abc123.vercel.app")
    assert on_vercel.allowed_hosts == ["api.usta.kg", "usta-abc123.vercel.app"]
    for bad in (
        {"SECRET_KEY": "short"},
        {"POSTGRES_PASSWORD": "postgres"},
        {"ALLOWED_HOSTS": "*"},
        {"RATE_LIMIT_BACKEND": "memory"},
        {"RATE_LIMIT_BACKEND": "memory", "WEB_CONCURRENCY": 2},  # each process would count alone
        {"SMTP_HOST": None},
        {"PAYMENT_WEBHOOK_SECRET": "short"},
        {"FRONTEND_URL": "http://usta.kg"},  # uploads would be served over plain http
        {"MEDIA_STORAGE": "s3"},  # without a bucket
        {"MEDIA_STORAGE": "vercel_blob"},  # without a token
        {"JOBS_ON_TRAFFIC_SECONDS": 60},  # without a secret for the scheduler
    ):
        with pytest.raises(ValidationError, match="Unsafe staging settings"):
            _deployed(**bad)
    # No real payment provider is connected yet, so production cannot start.
    with pytest.raises(ValidationError, match="cannot be 'fake' in production"):
        _deployed(ENVIRONMENT="production")
    assert _deployed(ENABLE_DOCS=True).docs_enabled
    # Emails may be off in a staging pilot, never in production.
    assert not _deployed(SMTP_HOST=None, REQUIRE_EMAIL_VERIFICATION=False).email_enabled
    with pytest.raises(ValidationError, match="REQUIRE_EMAIL_VERIFICATION"):
        _deployed(ENVIRONMENT="production", REQUIRE_EMAIL_VERIFICATION=False)
    # Without Redis: counters in Postgres, or in memory when there is a single API process.
    assert _deployed(RATE_LIMIT_BACKEND="postgres").RATE_LIMIT_BACKEND == "postgres"
    assert _deployed(RATE_LIMIT_BACKEND="memory", WEB_CONCURRENCY=1).RATE_LIMIT_BACKEND == "memory"


def test_local_settings_get_a_secret_key() -> None:
    local = Settings.model_validate({"SECRET_KEY": ""})
    assert len(local.SECRET_KEY) >= 32 and local.docs_enabled


def test_redis_url() -> None:
    assert Settings.model_validate({"REDIS_HOST": "cache"}).REDIS_URL == "redis://cache:6379/0"
    managed = Settings.model_validate(
        {"REDIS_HOST": "cache", "REDIS_PASSWORD": "p@ss/w:rd", "REDIS_TLS": True}
    )
    assert managed.REDIS_URL == "rediss://:p%40ss%2Fw%3Ard@cache:6379/0"

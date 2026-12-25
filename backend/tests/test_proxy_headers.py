"""Rate limits must see the user's address, not the web app's: every browser request reaches the
API through the frontend's /api/v1 rewrite. X-Forwarded-For is believed only from a trusted proxy."""

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from main import app
from tests.conftest import create_user

API = settings.API_V1_STR


async def failed_logins(client: AsyncClient, forwarded_for: str, count: int) -> list[int]:
    return [
        (
            await client.post(
                f"{API}/auth/login",
                data={"username": "user@example.com", "password": "wrong"},
                headers={"X-Forwarded-For": forwarded_for},
            )
        ).status_code
        for _ in range(count)
    ]


@pytest.mark.usefixtures("rate_limits")
async def test_each_user_behind_a_trusted_proxy_has_their_own_limit(
    client: AsyncClient, db: AsyncSession
) -> None:
    # The test client connects from 127.0.0.1, which is trusted by default.
    await create_user(db, "user@example.com")
    assert (await failed_logins(client, "203.0.113.7", 11))[-1] == 429
    assert await failed_logins(client, "203.0.113.8", 1) == [401]
    # A load balancer appends the address it saw; a value the client sent before it is ignored.
    assert await failed_logins(client, "203.0.113.8, 203.0.113.7", 1) == [429]


@pytest.mark.usefixtures("rate_limits")
async def test_forwarded_for_from_an_untrusted_client_is_ignored(db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    transport = ASGITransport(app=app, client=("198.51.100.1", 40000))
    async with AsyncClient(transport=transport, base_url="https://test") as client:
        codes = [(await failed_logins(client, f"203.0.113.{i}", 1))[0] for i in range(11)]
    assert codes[-1] == 429


def test_trusted_proxies_must_be_addresses() -> None:
    assert Settings(TRUSTED_PROXIES="10.0.0.0/8, 127.0.0.1").TRUSTED_PROXIES == ["10.0.0.0/8", "127.0.0.1"]
    with pytest.raises(ValidationError, match="TRUSTED_PROXIES"):
        Settings(TRUSTED_PROXIES="*")

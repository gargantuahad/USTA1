"""Rate limits must see the user's address, not the web app's: every browser request reaches the
API through the frontend's /api/v1 rewrite. X-Forwarded-For is believed only from a trusted proxy."""

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.unix_socket_proxy import UnixSocketProxyMiddleware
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


def over_unix_socket(hops: int) -> ASGIApp:
    """The app as PythonAnywhere serves it: on a unix socket, so connections have no address."""
    proxied = UnixSocketProxyMiddleware(app, hops=hops)

    async def no_peer_address(scope: Scope, receive: Receive, send: Send) -> None:
        scope["client"] = None
        await proxied(scope, receive, send)

    return no_peer_address


@pytest.mark.usefixtures("rate_limits")
async def test_each_user_behind_a_unix_socket_proxy_has_their_own_limit(db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    transport = ASGITransport(app=over_unix_socket(hops=2))
    async with AsyncClient(transport=transport, base_url="https://test") as client:
        # The host's proxy appended the visitor, then (for the web app's /api/v1 rewrite) the web
        # app's server.
        assert (await failed_logins(client, "203.0.113.7, 192.0.2.1", 11))[-1] == 429
        assert await failed_logins(client, "203.0.113.8, 192.0.2.1", 1) == [401]
        # Anything the visitor wrote further left is ignored.
        assert await failed_logins(client, "203.0.113.8, 203.0.113.7, 192.0.2.1", 1) == [429]


async def test_unix_socket_proxy_believes_only_a_full_chain() -> None:
    seen: dict[str, object] = {}

    async def record(scope: Scope, receive: Receive, send: Send) -> None:
        seen.update(client=scope["client"], scheme=scope["scheme"])

    async def receive() -> Message:
        return {"type": "http.request"}

    async def send(message: Message) -> None:
        pass

    async def call(client: tuple[str, int] | None, *headers: tuple[str, str]) -> None:
        scope: Scope = {
            "type": "http",
            "client": client,
            "scheme": "http",
            "headers": [(name.encode(), value.encode()) for name, value in headers],
        }
        await UnixSocketProxyMiddleware(record, hops=2)(scope, receive, send)

    # A proxy is missing, or the entry is not an address: the client stays unknown, not guessed.
    await call(None, ("x-forwarded-for", "203.0.113.7"))
    assert seen["client"] is None
    await call(None, ("x-forwarded-for", "nonsense, 192.0.2.1"))
    assert seen["client"] is None
    # Repeated headers form one list; the scheme comes from the last proxy.
    await call(
        None,
        ("x-forwarded-for", "203.0.113.7"),
        ("x-forwarded-for", "192.0.2.1"),
        ("x-forwarded-proto", "http, https"),
    )
    assert seen == {"client": ("203.0.113.7", 0), "scheme": "https"}
    # A TCP connection keeps its address: TRUSTED_PROXIES decides there.
    await call(("198.51.100.1", 40000), ("x-forwarded-for", "203.0.113.7, 192.0.2.1"))
    assert seen == {"client": ("198.51.100.1", 40000), "scheme": "http"}

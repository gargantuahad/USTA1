"""Test setup: a dedicated PostgreSQL database, migrated with Alembic, emptied between tests.

The database name always comes from TEST_POSTGRES_DB (default "usta_test"), never from
POSTGRES_DB, so the tests can never truncate a development database by accident.
"""

import os

os.environ["POSTGRES_DB"] = os.environ.get("TEST_POSTGRES_DB", "usta_test")
# DATABASE_URL would win over POSTGRES_DB; a hosted database must never be reachable from tests.
os.environ.pop("DATABASE_URL", None)
os.environ.pop("DATABASE_URL_UNPOOLED", None)
# Uploads go to a fresh temporary directory, never to backend/media.
import tempfile

os.environ["MEDIA_DIR"] = tempfile.mkdtemp(prefix="usta-test-media-")

import re
import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import asyncpg
import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import command
from app.api.rate_limit import limiter
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import Base, async_session_maker, engine
from app.domain.marketplace import Order, OrderStatus
from app.domain.user import Profile, User, UserRole, UserStatus
from app.infrastructure.email import Email, get_email_sender
from main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent
PASSWORD = "correct-horse-battery"


async def _recreate_database() -> None:
    assert not (settings.DATABASE_URL or settings.DATABASE_URL_UNPOOLED), "refusing to use DATABASE_URL"
    assert settings.POSTGRES_DB.endswith("_test"), "refusing to use a non-test database"
    conn = await asyncpg.connect(
        host=settings.POSTGRES_SERVER,
        port=settings.POSTGRES_PORT,
        user=settings.POSTGRES_USER,
        password=settings.POSTGRES_PASSWORD,
        database="postgres",
    )
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{settings.POSTGRES_DB}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{settings.POSTGRES_DB}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
async def database() -> AsyncIterator[None]:
    await _recreate_database()
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "head")
    yield
    await engine.dispose()


class CapturingEmailSender:
    def __init__(self) -> None:
        self.sent: list[Email] = []

    async def send(self, email: Email) -> None:
        self.sent.append(email)

    def token_from_last(self, to: str) -> str:
        email = next(e for e in reversed(self.sent) if e.to == to)
        match = re.search(r"token=([A-Za-z0-9_-]+)", email.body)
        assert match, email.body
        return match.group(1)


@pytest.fixture(autouse=True)
def outbox() -> Iterator[CapturingEmailSender]:
    sender = CapturingEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: sender
    yield sender
    app.dependency_overrides.pop(get_email_sender, None)


@pytest.fixture(autouse=True)
def no_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Most tests make many requests from one client; tests of the limits use `rate_limits`."""
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)


@pytest.fixture
def rate_limits(no_rate_limits: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    # The counters' clock stands still, or a test that crosses a window boundary would fail.
    now = time.time()
    monkeypatch.setattr("app.api.rate_limit.time", SimpleNamespace(time=lambda: now))


@pytest.fixture(autouse=True)
async def clean_tables(database: None) -> AsyncIterator[None]:
    await limiter.reset()
    yield
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with async_session_maker() as session:
        yield session


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    # https so the Secure refresh-token cookie is sent back.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as c:
        yield c


async def create_user(
    db: AsyncSession,
    email: str,
    role: UserRole = UserRole.BUYER,
    status: UserStatus = UserStatus.ACTIVE,
    full_name: str | None = None,
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        role=role,
        status=status,
        is_verified=status == UserStatus.ACTIVE,
    )
    user.profile = Profile(full_name=full_name or email.split("@")[0].title(), languages=[])
    db.add(user)
    await db.commit()
    return user


async def auth_headers(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post(
        f"{settings.API_V1_STR}/auth/login", data={"username": email, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


GIG_PAYLOAD: dict[str, Any] = {
    "title": "Logo design for your small business",
    "description": "A clean, modern logo with three concepts and full source files. " * 2,
    "short_description": "Modern logos",
    "delivery_time_days": 5,
    "tags": ["logo", "branding"],
    "requirements": "Your company name and colours",
    "faq": [{"question": "Do I get source files?", "answer": "Yes, AI and SVG."}],
    "images": ["https://cdn.example.com/a.png", "https://cdn.example.com/b.png"],
    "packages": [
        {
            "type": "basic",
            "title": "Basic",
            "description": "One concept",
            "price": 1500000,
            "delivery_time_days": 3,
            "revisions": 1,
        },
        {
            "type": "premium",
            "title": "Premium",
            "description": "Three concepts",
            "price": 4500000,
            "delivery_time_days": 7,
            "revisions": 3,
        },
    ],
}


@dataclass
class Market:
    """Users, a category and one published gig, plus their auth headers."""

    admin: User
    seller: User
    buyer: User
    other: User
    h: dict[str, dict[str, str]]
    category: dict[str, Any]
    gig: dict[str, Any]

    @property
    def package_id(self) -> int:
        return int(self.gig["packages"][0]["id"])


@pytest.fixture
async def market(client: AsyncClient, db: AsyncSession) -> Market:
    api = settings.API_V1_STR
    admin = await create_user(db, "admin@example.com", role=UserRole.ADMIN)
    seller = await create_user(db, "seller@example.com", role=UserRole.SELLER, full_name="Dana")
    buyer = await create_user(db, "buyer@example.com", full_name="Arman")
    other = await create_user(db, "other@example.com", role=UserRole.SELLER, full_name="Other")
    h = {
        "anon": {},
        "admin": await auth_headers(client, "admin@example.com"),
        "seller": await auth_headers(client, "seller@example.com"),
        "buyer": await auth_headers(client, "buyer@example.com"),
        "other": await auth_headers(client, "other@example.com"),
    }
    category = await client.post(
        f"{api}/categories", json={"name": "Design", "slug": "design"}, headers=h["admin"]
    )
    assert category.status_code == 201, category.text
    gig = await client.post(
        f"{api}/gigs", json={**GIG_PAYLOAD, "category_id": category.json()["id"]}, headers=h["seller"]
    )
    assert gig.status_code == 201, gig.text
    gig_id = gig.json()["id"]
    submitted = await client.patch(
        f"{api}/gigs/{gig_id}/status", json={"status": "pending_review"}, headers=h["seller"]
    )
    assert submitted.status_code == 200, submitted.text
    approved = await client.post(f"{api}/admin/gigs/{gig_id}/approve", headers=h["admin"])
    assert approved.status_code == 200, approved.text
    return Market(admin, seller, buyer, other, h, category.json(), approved.json())


async def pay(
    client: AsyncClient, market: Market, order_id: int, outcome: str = "succeeded"
) -> dict[str, Any]:
    """Checkout, then confirm through the fake provider's signed webhook."""
    api = settings.API_V1_STR
    checkout = await client.post(f"{api}/orders/{order_id}/checkout", headers=market.h["buyer"])
    assert checkout.status_code == 200, checkout.text
    payment: dict[str, Any] = checkout.json()
    paid = await client.post(
        f"{api}/payments/fake/{payment_id(payment)}", json={"outcome": outcome}, headers=market.h["buyer"]
    )
    assert paid.status_code == 200, paid.text
    return payment


def payment_id(checkout: dict[str, Any]) -> str:
    """The provider's payment id, from the checkout URL the fake provider builds."""
    url = str(checkout["checkout_url"])
    return url.split("payment=")[1].split("&")[0]


async def place_order(client: AsyncClient, market: Market, status: str | None = "active") -> dict[str, Any]:
    """Order the basic package as the buyer. Unless status is None or "pending_payment", pay for
    it through the fake provider, then force any later status directly."""
    response = await client.post(
        f"{settings.API_V1_STR}/orders",
        json={"gig_id": market.gig["id"], "package_id": market.package_id},
        headers=market.h["buyer"],
    )
    assert response.status_code == 201, response.text
    order: dict[str, Any] = response.json()
    if status in (None, "pending_payment"):
        return order
    await pay(client, market, order["id"])
    if status != "active":
        await set_order_status(order["id"], status)
    order["status"] = status
    return order


async def set_order_status(order_id: int, status: str, **values: Any) -> None:
    async with async_session_maker() as session:
        await session.execute(
            update(Order).where(Order.id == order_id).values(status=OrderStatus(status), **values)
        )
        await session.commit()

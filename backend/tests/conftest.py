"""Test setup: a dedicated PostgreSQL database, migrated with Alembic, emptied between tests.

The database name always comes from TEST_POSTGRES_DB (default "usta_test"), never from
POSTGRES_DB, so the tests can never truncate a development database by accident.
"""

import os

os.environ["POSTGRES_DB"] = os.environ.get("TEST_POSTGRES_DB", "usta_test")

from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import command
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import Base, async_session_maker, engine
from app.domain.user import Profile, User, UserRole, UserStatus
from main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent
PASSWORD = "correct-horse-battery"


async def _recreate_database() -> None:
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


@pytest.fixture(autouse=True)
async def clean_tables(database: None) -> AsyncIterator[None]:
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

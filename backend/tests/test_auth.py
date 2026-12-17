from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_token
from app.domain.user import User, UserRole, UserStatus
from tests.conftest import PASSWORD, auth_headers, create_user

API = settings.API_V1_STR


async def register(client: AsyncClient, email: str, role: str = "buyer") -> dict[str, object]:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": "Aida Seitkali", "role": role},
    )
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def test_register_login_me(client: AsyncClient, db: AsyncSession) -> None:
    body = await register(client, "Aida@Example.com")
    assert body["email"] == "aida@example.com"
    assert body["status"] == "pending_verification"
    assert "password_hash" not in body
    assert body["profile"]["full_name"] == "Aida Seitkali"  # type: ignore[index]

    # Not verified yet: login is refused.
    response = await client.post(
        f"{API}/auth/login", data={"username": "aida@example.com", "password": PASSWORD}
    )
    assert response.status_code == 403

    # Email verification arrives in Phase 2; activate directly.
    await db.execute(update(User).where(User.email == "aida@example.com").values(status=UserStatus.ACTIVE))
    await db.commit()

    headers = await auth_headers(client, "aida@example.com")
    me = await client.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["email"] == "aida@example.com"
    assert me.json()["profile"]["full_name"] == "Aida Seitkali"
    assert me.json()["last_login_at"] is not None


async def test_register_rejects_duplicate_email(client: AsyncClient) -> None:
    await register(client, "dup@example.com")
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "DUP@example.com", "password": PASSWORD, "full_name": "X"},
    )
    assert response.status_code == 400


async def test_register_cannot_create_admin(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "evil@example.com", "password": PASSWORD, "full_name": "X", "role": "admin"},
    )
    assert response.status_code == 422


async def test_wrong_password(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    response = await client.post(
        f"{API}/auth/login", data={"username": "user@example.com", "password": "wrong-password"}
    )
    assert response.status_code == 401


async def test_missing_or_invalid_token_is_401(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    bad = {"Authorization": "Bearer not-a-jwt"}
    assert (await client.get(f"{API}/auth/me", headers=bad)).status_code == 401


async def test_refresh_token_is_not_an_access_token(client: AsyncClient, db: AsyncSession) -> None:
    user = await create_user(db, "user@example.com")
    refresh = create_token(user.id, "refresh")
    response = await client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {refresh}"})
    assert response.status_code == 401


async def test_refresh_issues_a_new_access_token(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com", role=UserRole.SELLER)
    await auth_headers(client, "user@example.com")  # sets the refresh cookie on the client
    response = await client.post(f"{API}/auth/refresh")
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    me = await client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200

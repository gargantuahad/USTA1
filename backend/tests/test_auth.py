import threading
from datetime import timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import settings
from app.core.security import ALGORITHM
from app.domain.user import RefreshToken, UserRole, UserStatus, UserToken
from app.utils.time import utcnow
from tests.conftest import PASSWORD, CapturingEmailSender, auth_headers, create_user

API = settings.API_V1_STR
NEW_PASSWORD = "a-brand-new-passphrase"


async def register(client: AsyncClient, email: str, role: str = "buyer") -> dict[str, object]:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": "Aida Seitkali", "role": role},
    )
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> int:
    response = await client.post(f"{API}/auth/login", data={"username": email, "password": password})
    return response.status_code


async def refresh_with(client: AsyncClient, token: str | None) -> int:
    """Call /refresh presenting exactly this refresh token."""
    client.cookies.clear()
    response = await client.post(f"{API}/auth/refresh", headers={"Cookie": f"refresh_token={token}"})
    return response.status_code


async def test_register_verify_login_me(client: AsyncClient, outbox: CapturingEmailSender) -> None:
    body = await register(client, "Aida@Example.com")
    assert body["email"] == "aida@example.com"
    assert body["status"] == "pending_verification"
    assert "password_hash" not in body
    assert body["profile"]["full_name"] == "Aida Seitkali"  # type: ignore[index]

    # Not verified yet: login is refused.
    assert await login(client, "aida@example.com") == 403

    token = outbox.token_from_last("aida@example.com")
    assert outbox.sent[-1].body.startswith("Добро пожаловать")
    verified = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert verified.status_code == 200, verified.text
    # Single use.
    again = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert again.status_code == 400

    headers = await auth_headers(client, "aida@example.com")
    me = await client.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["status"] == "active"
    assert me.json()["is_verified"] is True
    assert me.json()["last_login_at"] is not None


async def test_resend_verification_invalidates_the_old_link(
    client: AsyncClient, outbox: CapturingEmailSender
) -> None:
    await register(client, "late@example.com")
    first = outbox.token_from_last("late@example.com")
    resent = await client.post(f"{API}/auth/resend-verification", json={"email": "late@example.com"})
    assert resent.status_code == 202
    second = outbox.token_from_last("late@example.com")
    assert first != second
    assert (await client.post(f"{API}/auth/verify-email", json={"token": first})).status_code == 400
    assert (await client.post(f"{API}/auth/verify-email", json={"token": second})).status_code == 200

    # Unknown emails get the same answer and no email.
    count = len(outbox.sent)
    unknown = await client.post(f"{API}/auth/resend-verification", json={"email": "nobody@example.com"})
    assert unknown.status_code == 202
    assert len(outbox.sent) == count


async def test_expired_verification_link(
    client: AsyncClient, db: AsyncSession, outbox: CapturingEmailSender
) -> None:
    await register(client, "slow@example.com")
    token = outbox.token_from_last("slow@example.com")
    await db.execute(update(UserToken).values(expires_at=utcnow() - timedelta(seconds=1)))
    await db.commit()
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 400


async def test_tokens_are_stored_hashed(
    client: AsyncClient, db: AsyncSession, outbox: CapturingEmailSender
) -> None:
    await register(client, "hash@example.com")
    token = outbox.token_from_last("hash@example.com")
    stored = (await db.execute(select(UserToken.token_hash))).scalar_one()
    assert token not in stored and len(stored) == 64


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


async def test_wrong_password_and_unknown_email(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    assert await login(client, "user@example.com", "wrong-password") == 401
    assert await login(client, "ghost@example.com") == 401


async def test_suspended_user_cannot_log_in(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "bad@example.com", status=UserStatus.SUSPENDED)
    assert await login(client, "bad@example.com") == 403


async def test_missing_or_invalid_token_is_401(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    bad = {"Authorization": "Bearer not-a-jwt"}
    assert (await client.get(f"{API}/auth/me", headers=bad)).status_code == 401


async def test_token_with_wrong_type_or_key_is_rejected(client: AsyncClient, db: AsyncSession) -> None:
    user = await create_user(db, "user@example.com")
    claims = {"sub": str(user.id), "exp": utcnow() + timedelta(minutes=5)}
    wrong_type = jwt.encode({**claims, "type": "refresh"}, settings.SECRET_KEY, algorithm=ALGORITHM)
    wrong_key = jwt.encode({**claims, "type": "access"}, "x" * 32, algorithm=ALGORITHM)
    expired = jwt.encode(
        {**claims, "type": "access", "exp": utcnow() - timedelta(seconds=1)},
        settings.SECRET_KEY,
        algorithm=ALGORITHM,
    )
    for token in (wrong_type, wrong_key, expired):
        response = await client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


async def test_refresh_rotates_and_detects_reuse(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com", role=UserRole.SELLER)
    await auth_headers(client, "user@example.com")  # sets the refresh cookie on the client
    first = client.cookies.get("refresh_token")
    assert first

    response = await client.post(f"{API}/auth/refresh")
    assert response.status_code == 200, response.text
    second = client.cookies.get("refresh_token")
    assert second and second != first
    me = await client.get(
        f"{API}/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"}
    )
    assert me.status_code == 200

    # An attacker replays the old token later: rejected, and the whole session family is revoked.
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.revoked_at.is_not(None))
        .values(revoked_at=utcnow() - timedelta(minutes=5))
    )
    await db.commit()
    assert await refresh_with(client, first) == 401
    assert await refresh_with(client, second) == 401


async def test_a_lost_refresh_response_does_not_sign_the_user_out(
    client: AsyncClient, db: AsyncSession
) -> None:
    """The browser sent the refresh, the token rotated, but the response never arrived (the page
    navigated away): the old token, presented again moments later, still works."""
    await create_user(db, "user@example.com")
    await auth_headers(client, "user@example.com")
    first = client.cookies.get("refresh_token") or ""
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200
    second = client.cookies.get("refresh_token") or ""

    assert await refresh_with(client, first) == 200
    assert await refresh_with(client, second) == 200  # the sign-in is still whole


async def test_no_grace_after_logout(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    await auth_headers(client, "user@example.com")
    first = client.cookies.get("refresh_token") or ""
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200
    assert (await client.post(f"{API}/auth/logout")).status_code == 200
    assert await refresh_with(client, first) == 401


async def test_logout_revokes_the_refresh_token(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    await auth_headers(client, "user@example.com")
    token = client.cookies.get("refresh_token")
    assert (await client.post(f"{API}/auth/logout")).status_code == 200
    assert await refresh_with(client, token or "") == 401


async def test_password_reset(client: AsyncClient, db: AsyncSession, outbox: CapturingEmailSender) -> None:
    await create_user(db, "forgetful@example.com")
    await auth_headers(client, "forgetful@example.com")  # an existing session
    old_session = client.cookies.get("refresh_token")

    sent = await client.post(f"{API}/auth/forgot-password", json={"email": "Forgetful@example.com"})
    assert sent.status_code == 202
    token = outbox.token_from_last("forgetful@example.com")
    unknown = await client.post(f"{API}/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 202
    assert unknown.json() == sent.json()

    reset = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert reset.status_code == 200, reset.text
    again = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": "another-one-123"}
    )
    assert again.status_code == 400

    assert await login(client, "forgetful@example.com") == 401
    assert await login(client, "forgetful@example.com", NEW_PASSWORD) == 200
    # Sessions from before the reset are gone.
    assert await refresh_with(client, old_session or "") == 401


async def test_change_password(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    headers = await auth_headers(client, "user@example.com")
    wrong = await client.post(
        f"{API}/auth/change-password",
        json={"current_password": "nope", "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert wrong.status_code == 400
    changed = await client.post(
        f"{API}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert changed.status_code == 200, changed.text
    active = await db.scalar(
        select(func.count()).select_from(RefreshToken).where(RefreshToken.revoked_at.is_(None))
    )
    assert active == 1
    assert await login(client, "user@example.com", NEW_PASSWORD) == 200


@pytest.mark.usefixtures("rate_limits")
async def test_login_is_rate_limited(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    codes = [await login(client, "user@example.com", "wrong") for _ in range(11)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


async def test_passwords_are_checked_off_the_event_loop(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Argon2 spends tens of milliseconds of CPU per check. On the event loop that would stall
    every other request in the process, so it runs in a worker thread."""
    threads: list[threading.Thread] = []
    check = security.verify_password

    def spy(password: str, hashed: str) -> bool:
        threads.append(threading.current_thread())
        return check(password, hashed)

    monkeypatch.setattr(security, "verify_password", spy)
    await create_user(db, "threads@example.com")
    await auth_headers(client, "threads@example.com")
    assert threads and threading.main_thread() not in threads

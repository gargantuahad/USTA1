"""Single-use email tokens and rotating refresh tokens."""

import uuid
from datetime import timedelta

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_token, new_opaque_token
from app.domain.user import RefreshToken, TokenPurpose, User, UserToken
from app.utils.time import utcnow

TOKEN_LIFETIMES = {
    TokenPurpose.VERIFY_EMAIL: timedelta(hours=settings.EMAIL_VERIFICATION_EXPIRE_HOURS),
    TokenPurpose.RESET_PASSWORD: timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
}


class TokenError(Exception):
    pass


async def issue_user_token(db: AsyncSession, user: User, purpose: TokenPurpose) -> str:
    """Create a single-use token and invalidate older unused ones for the same purpose."""
    now = utcnow()
    await db.execute(
        update(UserToken)
        .where(UserToken.user_id == user.id, UserToken.purpose == purpose, UserToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw = new_opaque_token()
    db.add(
        UserToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=now + TOKEN_LIFETIMES[purpose],
        )
    )
    return raw


async def consume_user_token(db: AsyncSession, raw: str, purpose: TokenPurpose) -> User:
    """Mark the token used and return its user; raise TokenError if invalid, used or expired."""
    result = await db.execute(
        select(UserToken)
        .where(UserToken.token_hash == hash_token(raw), UserToken.purpose == purpose)
        .with_for_update()
    )
    token = result.scalar_one_or_none()
    now = utcnow()
    if token is None or token.used_at is not None or token.expires_at <= now:
        raise TokenError("invalid or expired token")
    token.used_at = now
    user = await db.get(User, token.user_id)
    if user is None:
        raise TokenError("invalid or expired token")
    return user


async def issue_refresh_token(db: AsyncSession, user_id: int, family_id: str | None = None) -> str:
    raw = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user_id,
            family_id=family_id or str(uuid.uuid4()),
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
    )
    return raw


async def rotate_refresh_token(db: AsyncSession, raw: str) -> tuple[int, str]:
    """Exchange a refresh token for a new one in the same family.

    Reusing a token that was already rotated revokes the whole family (it was probably stolen),
    except within REFRESH_REUSE_GRACE_SECONDS of its rotation while the family is still active:
    then the client most likely never received the new token, and gets another one. Logout,
    password changes and detected theft revoke the whole family, so no grace applies after them.
    Commits the reuse revocation itself so it survives the error.
    """
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)).with_for_update()
    )
    token = result.scalar_one_or_none()
    now = utcnow()
    if token is None or token.expires_at <= now:
        raise TokenError("invalid refresh token")
    if token.revoked_at is not None:
        grace = timedelta(seconds=settings.REFRESH_REUSE_GRACE_SECONDS)
        if now - token.revoked_at <= grace and await _family_active(db, token.family_id):
            return token.user_id, await issue_refresh_token(db, token.user_id, token.family_id)
        await revoke_family(db, token.family_id)
        await db.commit()
        raise TokenError("refresh token reuse detected")
    token.revoked_at = now
    new_raw = await issue_refresh_token(db, token.user_id, token.family_id)
    return token.user_id, new_raw


async def _family_active(db: AsyncSession, family_id: str) -> bool:
    now = utcnow()
    active = exists().where(
        RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > now
    )
    return bool(await db.scalar(select(active)))


async def revoke_family(db: AsyncSession, family_id: str) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def revoke_refresh_token_family(db: AsyncSession, raw: str) -> None:
    result = await db.execute(
        select(RefreshToken.family_id).where(RefreshToken.token_hash == hash_token(raw))
    )
    family_id = result.scalar_one_or_none()
    if family_id is not None:
        await revoke_family(db, family_id)


async def revoke_all_refresh_tokens(db: AsyncSession, user_id: int) -> None:
    """Sign the user out everywhere (password change or reset, suspension)."""
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )

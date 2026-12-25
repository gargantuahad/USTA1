"""Erasing an account when its owner asks for it (docs/RUNBOOKS.md)."""

import secrets

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from app.application import ledger
from app.core.security import hash_password
from app.domain.marketplace import Favorite, Gig, GigImage, GigStatus, Notification, Order, OrderStatus
from app.domain.operations import AdminAction
from app.domain.payments import Payout, PayoutStatus
from app.domain.user import RefreshToken, User, UserRole, UserStatus, UserToken

ERASED_NAME = "Удалённый пользователь"


class CannotErase(Exception):
    """Something unfinished still needs this person."""


async def erase_account(db: AsyncSession, user: User) -> None:
    """Remove what identifies the person and close the account for good.

    Orders, their messages, reviews and the ledger stay: the other side and the books need them.
    They now show ERASED_NAME. Uploaded images nothing refers to any more are deleted by the
    worker."""
    if user.role == UserRole.ADMIN:
        raise CannotErase("Admin accounts are not erased here")
    unfinished = await db.scalar(
        select(Order.id).where(
            (Order.buyer_id == user.id) | (Order.seller_id == user.id),
            Order.status.not_in([OrderStatus.COMPLETED, OrderStatus.CANCELLED]),
        )
    )
    if unfinished:
        raise CannotErase(f"Order #{unfinished} is not finished")
    unpaid = select(Payout.id).where(Payout.seller_id == user.id, Payout.status == PayoutStatus.PENDING)
    if await ledger.balance(db, ledger.seller_payable(user.id)) or await db.scalar(unpaid):
        raise CannotErase("Earnings are still waiting to be paid out")

    user.email = f"deleted-{user.id}@example.com"  # a domain nobody can own; frees the real address
    user.password_hash = await run_in_threadpool(hash_password, secrets.token_urlsafe(32))
    user.status = UserStatus.SUSPENDED
    if user.profile:
        user.profile.full_name = ERASED_NAME
        user.profile.avatar_url = user.profile.bio = user.profile.country = user.profile.city = None
        user.profile.languages = []
    gigs = select(Gig.id).where(Gig.seller_id == user.id)
    await db.execute(delete(GigImage).where(GigImage.gig_id.in_(gigs)))
    await db.execute(update(Gig).where(Gig.seller_id == user.id).values(status=GigStatus.DELETED))
    for table in (Favorite, Notification, RefreshToken, UserToken):
        await db.execute(delete(table).where(table.user_id == user.id))
    about_user = select(AdminAction).where(
        AdminAction.target_type == "user", AdminAction.target_id == user.id
    )
    for action in await db.scalars(about_user):
        action.details = {key: value for key, value in action.details.items() if key != "email"}


async def find_account(db: AsyncSession, email: str) -> User | None:
    found: User | None = await db.scalar(
        select(User).where(User.email == email.strip().lower()).options(selectinload(User.profile))
    )
    return found

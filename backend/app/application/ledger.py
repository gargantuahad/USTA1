"""Double-entry bookkeeping for the money that moves through the platform.

Every business event posts one journal whose entries sum to zero. Positive amounts are
debits, negative are credits. The platform's accounts:

    platform:provider        money the payment provider holds for us (asset, positive)
    platform:escrow          paid orders not yet released or refunded (we owe it, negative)
    platform:revenue         our fees (negative = earned)
    platform:refunds_pending refunds decided but not yet sent back by the provider
    platform:payouts_pending payouts created but not yet confirmed by the provider
    seller:<id>:payable      what we owe a seller (negative = we owe them)

`reconcile()` checks the books against the orders, refunds and payouts tables.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domain.marketplace import EscrowStatus, Order
from app.domain.payments import (
    LedgerAccount,
    LedgerEntry,
    Payout,
    PayoutStatus,
    Refund,
    RefundStatus,
)

PROVIDER = "platform:provider"
ESCROW = "platform:escrow"
REVENUE = "platform:revenue"
REFUNDS_PENDING = "platform:refunds_pending"
PAYOUTS_PENDING = "platform:payouts_pending"


def seller_payable(seller_id: int) -> str:
    return f"seller:{seller_id}:payable"


class UnbalancedJournal(Exception):
    pass


async def _account_id(db: AsyncSession, code: str, currency: str) -> int:
    user_id = int(code.split(":")[1]) if code.startswith("seller:") else None
    await db.execute(
        insert(LedgerAccount)
        .values(code=code, currency=currency, user_id=user_id)
        .on_conflict_do_nothing(constraint="uq_ledger_accounts_code_currency")
    )
    result = await db.execute(
        select(LedgerAccount.id).where(LedgerAccount.code == code, LedgerAccount.currency == currency)
    )
    return result.scalar_one()


async def post(
    db: AsyncSession,
    lines: list[tuple[str, int]],
    *,
    currency: str,
    description: str,
    order_id: int | None = None,
) -> str:
    """Write one balanced journal. Zero lines are dropped; the rest must sum to zero."""
    lines = [(code, amount) for code, amount in lines if amount != 0]
    if sum(amount for _, amount in lines) != 0:
        raise UnbalancedJournal(f"{description}: {lines}")
    journal_id = str(uuid.uuid4())
    for code, amount in lines:
        db.add(
            LedgerEntry(
                journal_id=journal_id,
                account_id=await _account_id(db, code, currency),
                amount=amount,
                order_id=order_id,
                description=description[:255],
            )
        )
    return journal_id


# --- Posting rules for each business event ----------------------------------------------


async def payment_captured(db: AsyncSession, order: Order, amount: int) -> None:
    await post(
        db,
        [(PROVIDER, amount), (ESCROW, -amount)],
        currency=order.currency,
        description=f"Payment captured for order #{order.id}",
        order_id=order.id,
    )


async def order_released(db: AsyncSession, order: Order) -> None:
    """The seller earned the order: escrow -> seller balance + platform fee."""
    await post(
        db,
        [
            (ESCROW, order.amount),
            (seller_payable(order.seller_id), -order.seller_amount),
            (REVENUE, -order.platform_fee),
        ],
        currency=order.currency,
        description=f"Order #{order.id} completed",
        order_id=order.id,
    )


async def order_refunded(db: AsyncSession, order: Order, refund_amount: int) -> None:
    """Full or partial refund decided. A partial refund pays the seller for the rest."""
    kept = order.amount - refund_amount
    await post(
        db,
        [
            (ESCROW, order.amount),
            (REFUNDS_PENDING, -refund_amount),
            (seller_payable(order.seller_id), -order.seller_amount if kept else 0),
            (REVENUE, -order.platform_fee if kept else 0),
        ],
        currency=order.currency,
        description=f"Refund of {refund_amount} decided for order #{order.id}",
        order_id=order.id,
    )


async def refund_sent(db: AsyncSession, refund: Refund) -> None:
    await post(
        db,
        [(REFUNDS_PENDING, refund.amount), (PROVIDER, -refund.amount)],
        currency=refund.currency,
        description=f"Refund #{refund.id} sent by the provider",
        order_id=refund.order_id,
    )


async def payout_created(db: AsyncSession, payout: Payout) -> None:
    await post(
        db,
        [(seller_payable(payout.seller_id), payout.amount), (PAYOUTS_PENDING, -payout.amount)],
        currency=payout.currency,
        description=f"Payout #{payout.id} created",
    )


async def payout_sent(db: AsyncSession, payout: Payout) -> None:
    await post(
        db,
        [(PAYOUTS_PENDING, payout.amount), (PROVIDER, -payout.amount)],
        currency=payout.currency,
        description=f"Payout #{payout.id} sent by the provider",
    )


async def payout_failed(db: AsyncSession, payout: Payout) -> None:
    """Give the money back to the seller's balance so a later payout can retry."""
    await post(
        db,
        [(PAYOUTS_PENDING, payout.amount), (seller_payable(payout.seller_id), -payout.amount)],
        currency=payout.currency,
        description=f"Payout #{payout.id} failed, returned to balance",
    )


# --- Balances and reconciliation --------------------------------------------------------


async def balance(db: AsyncSession, code: str, currency: str | None = None) -> int:
    currency = currency or settings.CURRENCY
    result = await db.execute(
        select(func.coalesce(func.sum(LedgerEntry.amount), 0))
        .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
        .where(LedgerAccount.code == code, LedgerAccount.currency == currency)
    )
    return int(result.scalar_one())


@dataclass
class Reconciliation:
    problems: list[str] = field(default_factory=list)
    balances: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.problems


async def reconcile(db: AsyncSession) -> Reconciliation:
    """Check that the books add up and agree with the operational tables."""
    report = Reconciliation()

    unbalanced = await db.execute(
        select(LedgerEntry.journal_id)
        .group_by(LedgerEntry.journal_id)
        .having(func.sum(LedgerEntry.amount) != 0)
    )
    for journal_id in unbalanced.scalars().all():
        report.problems.append(f"journal {journal_id} does not sum to zero")

    rows = await db.execute(
        select(LedgerAccount.code, LedgerAccount.currency, func.sum(LedgerEntry.amount))
        .join(LedgerEntry, LedgerEntry.account_id == LedgerAccount.id)
        .group_by(LedgerAccount.code, LedgerAccount.currency)
    )
    per_currency: dict[str, int] = defaultdict(int)
    for code, currency, total in rows.all():
        report.balances[f"{code}:{currency}" if currency != settings.CURRENCY else code] = int(total)
        per_currency[currency] += int(total)
    for currency, total in per_currency.items():
        if total != 0:
            report.problems.append(f"{currency} ledger does not sum to zero ({total})")

    async def expect(code: str, expected: int, what: str) -> None:
        actual = -report.balances.get(code, 0)
        if actual != expected:
            report.problems.append(f"{code} is {actual}, but {what} add up to {expected}")

    held = await db.scalar(
        select(func.coalesce(func.sum(Order.amount), 0)).where(Order.escrow_status == EscrowStatus.HELD)
    )
    await expect(ESCROW, int(held or 0), "orders in escrow")
    pending_refunds = await db.scalar(
        select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.status != RefundStatus.SUCCEEDED)
    )
    await expect(REFUNDS_PENDING, int(pending_refunds or 0), "unsent refunds")
    pending_payouts = await db.scalar(
        select(func.coalesce(func.sum(Payout.amount), 0)).where(Payout.status == PayoutStatus.PENDING)
    )
    await expect(PAYOUTS_PENDING, int(pending_payouts or 0), "pending payouts")

    # Each seller's balance = earned on released orders not yet in a live payout.
    earned = await db.execute(
        select(Order.seller_id, func.sum(Order.seller_amount))
        .outerjoin(Payout, Payout.id == Order.payout_id)
        .where(
            Order.escrow_status.in_([EscrowStatus.RELEASED, EscrowStatus.PARTIAL_REFUND]),
            (Order.payout_id.is_(None)) | (Payout.status == PayoutStatus.FAILED),
        )
        .group_by(Order.seller_id)
    )
    expected_sellers = {seller_payable(seller_id): int(total) for seller_id, total in earned.all()}
    seller_codes = {code for code in report.balances if code.startswith("seller:")} | expected_sellers.keys()
    for code in sorted(seller_codes):
        await expect(code, expected_sellers.get(code, 0), "the seller's unpaid completed orders")
    return report

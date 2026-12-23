"""Payments, refunds, payouts, provider webhook events, and the double-entry ledger.

Amounts are integers in the smallest currency unit (tyiyn for KGS).
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import BaseModel
from app.domain.marketplace import Order


class PaymentStatus(enum.StrEnum):
    PENDING = "pending"  # checkout created, waiting for the buyer
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"  # the order expired or was cancelled before payment


class Payment(BaseModel):
    """One checkout attempt for an order. A failed attempt can be followed by a new one."""

    __tablename__ = "payments"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    provider_payment_id: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False
    )
    checkout_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    order: Mapped[Order] = relationship(lazy="raise")

    __table_args__ = (
        UniqueConstraint("provider", "provider_payment_id", name="uq_payments_provider_id"),
        Index("ix_payments_order_id", "order_id"),
        Index("ix_payments_status", "status"),
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
    )


class RefundStatus(enum.StrEnum):
    PENDING = "pending"  # decided; the worker asks the provider to send the money back
    SUCCEEDED = "succeeded"
    FAILED = "failed"  # gave up after retries: needs a person


class Refund(BaseModel):
    __tablename__ = "refunds"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[RefundStatus] = mapped_column(
        Enum(RefundStatus), default=RefundStatus.PENDING, nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    provider_refund_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    payment: Mapped[Payment] = relationship(lazy="raise")

    __table_args__ = (
        Index("ix_refunds_order_id", "order_id"),
        Index("ix_refunds_status", "status"),
        CheckConstraint("amount > 0", name="ck_refunds_amount_positive"),
    )


class PayoutStatus(enum.StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"  # gave up after retries; the money went back to the seller's balance


class Payout(BaseModel):
    """Money sent to a seller for completed orders older than the hold period."""

    __tablename__ = "payouts"

    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[PayoutStatus] = mapped_column(
        Enum(PayoutStatus), default=PayoutStatus.PENDING, nullable=False
    )
    provider_payout_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_payouts_seller_id", "seller_id"),
        Index("ix_payouts_status", "status"),
        CheckConstraint("amount > 0", name="ck_payouts_amount_positive"),
    )


class PaymentEvent(BaseModel):
    """Every verified webhook, stored once. The unique key makes redelivered events no-ops."""

    __tablename__ = "payment_events"

    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_payment_events_provider_event"),)


class LedgerAccount(BaseModel):
    """An account in the ledger, e.g. "platform:escrow" or "seller:42:payable".

    Sign convention: entries are debits when positive and credits when negative, and every
    journal sums to zero. Money the platform holds at the provider is a positive balance;
    money it owes (escrow, seller balances, pending refunds) is a negative balance.
    """

    __tablename__ = "ledger_accounts"

    code: Mapped[str] = mapped_column(String(100), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)

    __table_args__ = (UniqueConstraint("code", "currency", name="uq_ledger_accounts_code_currency"),)


class LedgerEntry(BaseModel):
    """One line of a journal. Entries are never updated or deleted; mistakes are reversed."""

    __tablename__ = "ledger_entries"

    journal_id: Mapped[str] = mapped_column(String(36), nullable=False)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("ledger_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), nullable=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)

    account: Mapped[LedgerAccount] = relationship(lazy="raise")

    __table_args__ = (
        Index("ix_ledger_entries_journal_id", "journal_id"),
        Index("ix_ledger_entries_account_id", "account_id"),
        Index("ix_ledger_entries_order_id", "order_id"),
        CheckConstraint("amount <> 0", name="ck_ledger_entries_amount_non_zero"),
    )

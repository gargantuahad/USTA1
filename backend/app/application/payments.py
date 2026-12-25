"""Checkout, provider webhooks, and settling refunds and payouts.

Webhooks are the only way an order becomes paid. Each verified event is stored once
(`payment_events`), so a redelivered event changes nothing, and it is processed in the same
transaction that records it: if processing fails, the provider retries the whole thing.
"""

import logging

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import ledger
from app.application import orders as order_service
from app.application.notifications import notify
from app.core.config import settings
from app.domain.marketplace import Order, OrderStatus
from app.domain.payments import (
    Payment,
    PaymentEvent,
    PaymentStatus,
    Payout,
    PayoutStatus,
    Refund,
    RefundStatus,
)
from app.infrastructure.payments.base import PaymentProvider, WebhookEvent
from app.utils.time import utcnow

logger = logging.getLogger(__name__)


class CheckoutError(Exception):
    pass


async def start_checkout(db: AsyncSession, order: Order, provider: PaymentProvider) -> Payment:
    """Return the order's open checkout, or create one. The caller holds the order lock."""
    if order.status != OrderStatus.PENDING_PAYMENT:
        raise CheckoutError(f"Order is {order.status}, not waiting for payment")
    existing = await db.execute(
        select(Payment).where(
            Payment.order_id == order.id,
            Payment.status == PaymentStatus.PENDING,
            Payment.provider == provider.name,
        )
    )
    payment = existing.scalars().first()
    if payment is not None:
        return payment
    session = await provider.create_checkout(
        reference=f"order-{order.id}",
        amount=order.amount,
        currency=order.currency,
        description=f"Usta order #{order.id}",
        return_url=f"{settings.FRONTEND_URL}/orders/{order.id}",
    )
    payment = Payment(
        order_id=order.id,
        provider=provider.name,
        provider_payment_id=session.provider_payment_id,
        amount=order.amount,
        currency=order.currency,
        checkout_url=session.checkout_url,
    )
    db.add(payment)
    await db.flush()
    return payment


async def handle_event(db: AsyncSession, provider: PaymentProvider, event: WebhookEvent) -> str:
    """Record and apply one verified event. Returns what happened, for logs and tests."""
    inserted = await db.execute(
        insert(PaymentEvent)
        .values(provider=provider.name, event_id=event.event_id, type=event.type, payload=event.raw)
        .on_conflict_do_nothing(constraint="uq_payment_events_provider_event")
        .returning(PaymentEvent.id)
    )
    event_row_id = inserted.scalar_one_or_none()
    if event_row_id is None:
        return "duplicate"

    handlers = {
        "payment.succeeded": _payment_succeeded,
        "payment.failed": _payment_failed,
        "refund.succeeded": _refund_succeeded,
        "refund.failed": _refund_failed,
        "payout.paid": _payout_paid,
        "payout.failed": _payout_failed,
    }
    handler = handlers.get(event.type)
    outcome = "ignored" if handler is None else await handler(db, provider, event)
    row = await db.get(PaymentEvent, event_row_id)
    assert row is not None
    row.processed_at = utcnow()
    if outcome.startswith("error"):
        row.error = outcome
        logger.error("Payment event %s (%s): %s", event.event_id, event.type, outcome)
    return outcome


async def _payment_by_provider_id(
    db: AsyncSession, provider: PaymentProvider, object_id: str
) -> Payment | None:
    result = await db.execute(
        select(Payment)
        .where(Payment.provider == provider.name, Payment.provider_payment_id == object_id)
        .with_for_update()
    )
    return result.scalar_one_or_none()


async def _payment_succeeded(db: AsyncSession, provider: PaymentProvider, event: WebhookEvent) -> str:
    payment = await _payment_by_provider_id(db, provider, event.object_id)
    if payment is None:
        return "error: unknown payment"
    if payment.status == PaymentStatus.SUCCEEDED:
        return "already applied"
    if event.amount != payment.amount or (event.currency or payment.currency) != payment.currency:
        # Never activate an order on a payment for the wrong amount. A person must look at it.
        expected = f"{payment.amount} {payment.currency}"
        return f"error: amount mismatch, expected {expected}, got {event.amount} {event.currency}"

    payment.status = PaymentStatus.SUCCEEDED
    payment.paid_at = utcnow()
    order = await order_service.lock_order(db, payment.order_id)
    assert order is not None
    if order.status == OrderStatus.PENDING_PAYMENT:
        await order_service.confirm_payment(db, order, payment)
        return "order paid"

    # The money arrived after the order expired or was cancelled (or was paid twice): send it back.
    db.add(
        Refund(
            order_id=order.id,
            payment_id=payment.id,
            amount=payment.amount,
            currency=payment.currency,
            reason=f"Payment arrived for an order that is {order.status}",
        )
    )
    await ledger.post(
        db,
        [(ledger.PROVIDER, payment.amount), (ledger.REFUNDS_PENDING, -payment.amount)],
        currency=payment.currency,
        description=f"Late payment for order #{order.id}, refunding",
        order_id=order.id,
    )
    return "refunding late payment"


async def _payment_failed(db: AsyncSession, provider: PaymentProvider, event: WebhookEvent) -> str:
    payment = await _payment_by_provider_id(db, provider, event.object_id)
    if payment is None:
        return "error: unknown payment"
    if payment.status != PaymentStatus.PENDING:
        return "already applied"
    payment.status = PaymentStatus.FAILED
    payment.failure_reason = event.reason or "declined"
    order = await db.get(Order, payment.order_id)
    assert order is not None
    notify(
        db,
        user_id=order.buyer_id,
        type="payment_failed",
        title="Payment Failed",
        message=f"Your payment for order #{order.id} did not go through. You can try again.",
        params={"order": order.id},
        entity_type="order",
        entity_id=order.id,
        action_url=f"/orders/{order.id}",
    )
    return "payment failed"


# --- Refunds and payouts (shared by webhooks and the worker) -----------------------------


async def settle_refund(db: AsyncSession, refund: Refund, provider_id: str | None = None) -> None:
    if refund.status == RefundStatus.SUCCEEDED:
        return
    refund.status = RefundStatus.SUCCEEDED
    refund.processed_at = utcnow()
    if provider_id:
        refund.provider_refund_id = provider_id
    await ledger.refund_sent(db, refund)
    order = await db.get(Order, refund.order_id)
    assert order is not None
    notify(
        db,
        user_id=order.buyer_id,
        type="refund_sent",
        title="Refund Sent",
        message=f"We refunded {refund.amount / 100:,.2f} {refund.currency} for order #{order.id}.",
        params={"order": order.id, "amount": refund.amount, "currency": refund.currency},
        entity_type="order",
        entity_id=order.id,
        action_url=f"/orders/{order.id}",
    )


def refund_attempt_failed(refund: Refund, error: str) -> None:
    refund.attempts += 1
    refund.last_error = error[:1000]
    if refund.attempts >= settings.PAYMENT_MAX_ATTEMPTS:
        # Leave the money in refunds_pending; an admin resolves it with the provider.
        refund.status = RefundStatus.FAILED
        logger.error("Refund #%s failed %s times: %s", refund.id, refund.attempts, error)


async def settle_payout(db: AsyncSession, payout: Payout, provider_id: str | None = None) -> None:
    if payout.status != PayoutStatus.PENDING:
        return
    payout.status = PayoutStatus.PAID
    payout.paid_at = utcnow()
    if provider_id:
        payout.provider_payout_id = provider_id
    await ledger.payout_sent(db, payout)
    notify(
        db,
        user_id=payout.seller_id,
        type="payout_sent",
        title="Payout Sent",
        message=f"We sent you {payout.amount / 100:,.2f} {payout.currency}.",
        params={"amount": payout.amount, "currency": payout.currency},
        entity_type="payout",
        entity_id=payout.id,
        action_url="/seller/earnings",
    )


async def fail_payout(db: AsyncSession, payout: Payout, error: str) -> None:
    """Give up on a payout: its orders and money go back to the seller's balance."""
    if payout.status != PayoutStatus.PENDING:
        return
    payout.status = PayoutStatus.FAILED
    payout.last_error = error[:1000]
    await ledger.payout_failed(db, payout)
    await db.execute(update(Order).where(Order.payout_id == payout.id).values(payout_id=None))
    logger.error("Payout #%s failed: %s", payout.id, error)


async def _refund_by_provider_id(db: AsyncSession, object_id: str) -> Refund | None:
    result = await db.execute(select(Refund).where(Refund.provider_refund_id == object_id).with_for_update())
    return result.scalar_one_or_none()


async def _refund_succeeded(db: AsyncSession, provider: PaymentProvider, event: WebhookEvent) -> str:
    refund = await _refund_by_provider_id(db, event.object_id)
    if refund is None:
        return "error: unknown refund"
    await settle_refund(db, refund)
    return "refund settled"


async def _refund_failed(db: AsyncSession, provider: PaymentProvider, event: WebhookEvent) -> str:
    refund = await _refund_by_provider_id(db, event.object_id)
    if refund is None:
        return "error: unknown refund"
    # Back to pending so the worker retries (until the attempt limit).
    refund.status = RefundStatus.PENDING
    refund.provider_refund_id = None
    refund_attempt_failed(refund, event.reason or "refund failed at the provider")
    return "refund failed"


async def _payout_by_provider_id(db: AsyncSession, object_id: str) -> Payout | None:
    result = await db.execute(select(Payout).where(Payout.provider_payout_id == object_id).with_for_update())
    return result.scalar_one_or_none()


async def _payout_paid(db: AsyncSession, provider: PaymentProvider, event: WebhookEvent) -> str:
    payout = await _payout_by_provider_id(db, event.object_id)
    if payout is None:
        return "error: unknown payout"
    await settle_payout(db, payout)
    return "payout settled"


async def _payout_failed(db: AsyncSession, provider: PaymentProvider, event: WebhookEvent) -> str:
    payout = await _payout_by_provider_id(db, event.object_id)
    if payout is None:
        return "error: unknown payout"
    await fail_payout(db, payout, event.reason or "payout failed at the provider")
    return "payout failed"

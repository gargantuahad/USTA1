"""Provider webhooks, the seller's earnings and payouts, and the fake provider's pay button."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, SellerUser
from app.application import payments as payment_service
from app.core.config import settings
from app.domain.marketplace import EscrowStatus, Order
from app.domain.payments import Payment, Payout, PayoutStatus
from app.infrastructure.payments import fake as fake_provider
from app.infrastructure.payments import get_payment_provider
from app.infrastructure.payments.base import InvalidWebhook, PaymentProvider
from app.schemas.common import PageParams
from app.schemas.payment import (
    FakePaymentOutcome,
    PayoutPage,
    PayoutResponse,
    SellerBalance,
    WebhookResult,
)
from app.utils.time import utcnow

router = APIRouter()

Provider = Annotated[PaymentProvider, Depends(get_payment_provider)]


@router.post("/webhooks/{provider_name}", response_model=WebhookResult)
async def provider_webhook(
    provider_name: str, request: Request, db: DbSession, provider: Provider
) -> WebhookResult:
    """Called by the payment provider. Authenticated by its signature, not by a user token."""
    if provider_name != provider.name:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider")
    body = await request.body()
    try:
        event = provider.parse_webhook(dict(request.headers), body)
    except InvalidWebhook as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid webhook: {exc}"
        ) from None
    result = await payment_service.handle_event(db, provider, event)
    await db.commit()
    return WebhookResult(result=result)


@router.post(
    "/fake/{provider_payment_id}",
    response_model=WebhookResult,
    include_in_schema=settings.PAYMENT_PROVIDER == "fake",
)
async def fake_pay(
    provider_payment_id: str,
    body: FakePaymentOutcome,
    current_user: CurrentUser,
    db: DbSession,
    provider: Provider,
) -> WebhookResult:
    """Development only: play the provider and confirm (or decline) the buyer's payment.

    Builds the same signed webhook a real provider would send and feeds it through the normal
    verification, so this exercises the production code path.
    """
    if provider.name != "fake" or settings.ENVIRONMENT == "production":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    result = await db.execute(select(Payment).where(Payment.provider_payment_id == provider_payment_id))
    payment = result.scalar_one_or_none()
    order = await db.get(Order, payment.order_id) if payment else None
    if payment is None or order is None or order.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    data = {"amount": payment.amount, "currency": payment.currency}
    if body.outcome == "failed":
        data["reason"] = "Card declined (simulated)"
    raw, headers = fake_provider.sign(
        fake_provider.event(f"payment.{body.outcome}", provider_payment_id, **data)
    )
    event = provider.parse_webhook(headers, raw)
    outcome = await payment_service.handle_event(db, provider, event)
    await db.commit()
    return WebhookResult(result=outcome)


@router.get("/balance", response_model=SellerBalance)
async def seller_balance(current_user: SellerUser, db: DbSession) -> SellerBalance:
    hold_cutoff = utcnow() - timedelta(days=settings.ESCROW_HOLD_DAYS)
    unpaid = (
        select(func.coalesce(func.sum(Order.seller_amount), 0))
        .outerjoin(Payout, Payout.id == Order.payout_id)
        .where(
            Order.seller_id == current_user.id,
            Order.escrow_status.in_([EscrowStatus.RELEASED, EscrowStatus.PARTIAL_REFUND]),
            Order.payout_id.is_(None),
        )
    )
    available = await db.scalar(unpaid.where(Order.completed_at <= hold_cutoff))
    total_unpaid = await db.scalar(unpaid)
    in_escrow = await db.scalar(
        select(func.coalesce(func.sum(Order.seller_amount), 0)).where(
            Order.seller_id == current_user.id, Order.escrow_status == EscrowStatus.HELD
        )
    )

    async def payouts(state: PayoutStatus) -> int:
        total = await db.scalar(
            select(func.coalesce(func.sum(Payout.amount), 0)).where(
                Payout.seller_id == current_user.id, Payout.status == state
            )
        )
        return int(total or 0)

    return SellerBalance(
        currency=settings.CURRENCY,
        available=int(available or 0),
        on_hold=int(total_unpaid or 0) - int(available or 0),
        in_escrow=int(in_escrow or 0),
        pending_payouts=await payouts(PayoutStatus.PENDING),
        paid_out=await payouts(PayoutStatus.PAID),
    )


@router.get("/payouts", response_model=PayoutPage)
async def my_payouts(
    current_user: SellerUser, db: DbSession, params: Annotated[PageParams, Query()]
) -> PayoutPage:
    query = select(Payout).where(Payout.seller_id == current_user.id)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.execute(
        query.order_by(Payout.created_at.desc(), Payout.id.desc()).offset(params.offset).limit(params.limit)
    )
    return PayoutPage.build([PayoutResponse.model_validate(p) for p in result.scalars().all()], total, params)

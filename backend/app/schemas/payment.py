from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.domain.payments import PaymentStatus, PayoutStatus, RefundStatus
from app.schemas.common import Page, PageParams


class CheckoutResponse(BaseModel):
    """Send the buyer to `checkout_url`. The order becomes active when the provider confirms."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    provider: str
    status: PaymentStatus
    amount: int
    currency: str
    checkout_url: str | None


class WebhookResult(BaseModel):
    result: str


class SellerBalance(BaseModel):
    currency: str
    available: int  # completed orders past the hold period, ready for the next payout
    on_hold: int  # completed, still inside the hold period
    in_escrow: int  # paid orders not completed yet
    pending_payouts: int
    paid_out: int


class PayoutResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amount: int
    currency: str
    status: PayoutStatus
    paid_at: datetime | None
    created_at: datetime


class PayoutPage(Page[PayoutResponse]):
    pass


class RefundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    payment_id: int
    amount: int
    currency: str
    status: RefundStatus
    reason: str
    attempts: int
    last_error: str | None
    processed_at: datetime | None
    created_at: datetime


class RefundFilters(PageParams):
    status: RefundStatus | None = None


class RefundPage(Page[RefundResponse]):
    pass


class ReconciliationResponse(BaseModel):
    ok: bool
    problems: list[str]
    balances: dict[str, int]


class FakePaymentOutcome(BaseModel):
    outcome: Literal["succeeded", "failed"] = "succeeded"

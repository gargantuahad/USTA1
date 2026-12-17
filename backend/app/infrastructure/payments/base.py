"""What the platform needs from a payment provider (PSP).

To connect a real provider (for example one that supports KZT and split payouts), implement
`PaymentProvider` in a new module next to fake.py and register it in `get_payment_provider`.
"""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

EventType = Literal[
    "payment.succeeded",
    "payment.failed",
    "refund.succeeded",
    "refund.failed",
    "payout.paid",
    "payout.failed",
]


@dataclass(frozen=True)
class CheckoutSession:
    provider_payment_id: str
    checkout_url: str


@dataclass(frozen=True)
class ProviderResult:
    """Outcome of a refund or payout request. "pending" means a webhook will follow."""

    provider_id: str
    status: Literal["succeeded", "pending", "failed"]
    error: str | None = None


@dataclass(frozen=True)
class WebhookEvent:
    event_id: str
    type: str  # one of EventType, or anything else (stored and ignored)
    object_id: str  # the provider's id of the payment, refund or payout
    amount: int | None = None
    currency: str | None = None
    reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class InvalidWebhook(Exception):
    """The webhook's signature, timestamp or body is not acceptable."""


class ProviderError(Exception):
    """The provider refused or failed a request; it may succeed on retry."""


class PaymentProvider(Protocol):
    name: str

    async def create_checkout(
        self, *, reference: str, amount: int, currency: str, description: str, return_url: str
    ) -> CheckoutSession: ...

    def parse_webhook(self, headers: dict[str, str], body: bytes) -> WebhookEvent:
        """Verify the signature and decode the event. Raise InvalidWebhook if anything is off."""
        ...

    async def refund(
        self, *, provider_payment_id: str, amount: int, currency: str, idempotency_key: str
    ) -> ProviderResult: ...

    async def payout(
        self, *, seller_id: int, amount: int, currency: str, idempotency_key: str
    ) -> ProviderResult: ...

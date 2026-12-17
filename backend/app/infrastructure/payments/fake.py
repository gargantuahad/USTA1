"""A stand-in payment provider for development, tests and staging. It moves no money.

Webhooks are signed exactly as a real provider would sign them (HMAC-SHA256 over
"<timestamp>.<body>" in the `Usta-Signature: t=...,v1=...` header), so the verification path
is the one production uses. `sign()` builds such a request for tests and the dev "pay" button.
"""

import hashlib
import hmac
import json
import time
import uuid
from typing import Any
from urllib.parse import urlencode

from app.core.config import settings
from app.infrastructure.payments.base import (
    CheckoutSession,
    InvalidWebhook,
    ProviderResult,
    WebhookEvent,
)

SIGNATURE_HEADER = "usta-signature"
TOLERANCE_SECONDS = 300


def _mac(secret: str, timestamp: int, body: bytes) -> str:
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def sign(
    event: dict[str, Any], *, timestamp: int | None = None, secret: str | None = None
) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(event).encode()
    ts = int(time.time()) if timestamp is None else timestamp
    mac = _mac(secret or settings.PAYMENT_WEBHOOK_SECRET, ts, body)
    return body, {SIGNATURE_HEADER: f"t={ts},v1={mac}", "content-type": "application/json"}


def event(type: str, object_id: str, **data: Any) -> dict[str, Any]:
    return {"id": f"evt_{uuid.uuid4().hex}", "type": type, "data": {"object_id": object_id, **data}}


class FakePaymentProvider:
    name = "fake"

    def __init__(self) -> None:
        # Tests set these to simulate provider outages.
        self.fail_refunds = False
        self.fail_payouts = False

    async def create_checkout(
        self, *, reference: str, amount: int, currency: str, description: str, return_url: str
    ) -> CheckoutSession:
        payment_id = f"fake_pay_{uuid.uuid4().hex}"
        query = urlencode({"payment": payment_id, "return": return_url})
        return CheckoutSession(
            provider_payment_id=payment_id, checkout_url=f"{settings.FRONTEND_URL}/checkout/fake?{query}"
        )

    def parse_webhook(self, headers: dict[str, str], body: bytes) -> WebhookEvent:
        header = {k.lower(): v for k, v in headers.items()}.get(SIGNATURE_HEADER, "")
        try:
            parts = dict(item.split("=", 1) for item in header.split(","))
            timestamp, given = int(parts["t"]), parts["v1"]
        except (KeyError, ValueError):
            raise InvalidWebhook("missing or malformed signature") from None
        if abs(time.time() - timestamp) > TOLERANCE_SECONDS:
            raise InvalidWebhook("timestamp outside the tolerance window")
        if not hmac.compare_digest(given, _mac(settings.PAYMENT_WEBHOOK_SECRET, timestamp, body)):
            raise InvalidWebhook("bad signature")
        try:
            payload = json.loads(body)
            data = payload["data"]
            return WebhookEvent(
                event_id=str(payload["id"]),
                type=str(payload["type"]),
                object_id=str(data["object_id"]),
                amount=int(data["amount"]) if "amount" in data else None,
                currency=data.get("currency"),
                reason=data.get("reason"),
                raw=payload,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidWebhook(f"malformed body: {exc}") from None

    async def refund(
        self, *, provider_payment_id: str, amount: int, currency: str, idempotency_key: str
    ) -> ProviderResult:
        if self.fail_refunds:
            return ProviderResult(provider_id="", status="failed", error="simulated outage")
        return ProviderResult(provider_id=f"fake_refund_{idempotency_key}", status="succeeded")

    async def payout(
        self, *, seller_id: int, amount: int, currency: str, idempotency_key: str
    ) -> ProviderResult:
        if self.fail_payouts:
            return ProviderResult(provider_id="", status="failed", error="simulated outage")
        return ProviderResult(provider_id=f"fake_payout_{idempotency_key}", status="succeeded")

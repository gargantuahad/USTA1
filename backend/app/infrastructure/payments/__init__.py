from functools import cache

from app.core.config import settings
from app.infrastructure.payments.base import PaymentProvider
from app.infrastructure.payments.fake import FakePaymentProvider


@cache
def get_payment_provider() -> PaymentProvider:
    """The configured provider (one instance per process). Tests override this dependency."""
    if settings.PAYMENT_PROVIDER == "fake":
        return FakePaymentProvider()
    raise RuntimeError(f"Unknown PAYMENT_PROVIDER {settings.PAYMENT_PROVIDER!r}")

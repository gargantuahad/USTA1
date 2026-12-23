"""Money end to end: checkout, webhooks, escrow, refunds, payouts, worker jobs, and the ledger.

Phase 3 exit criteria: pay -> deliver -> approve -> payout, and pay -> dispute -> partial
refund, both ending with books that reconcile.
"""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import ledger
from app.core.config import settings
from app.db.session import engine
from app.domain.marketplace import Notification, Order
from app.domain.payments import Payment, Payout, Refund
from app.infrastructure.payments import fake
from app.infrastructure.payments.fake import FakePaymentProvider
from app.utils.time import utcnow
from app.worker import run_job
from tests.conftest import Market, pay, payment_id, place_order

API = settings.API_V1_STR
WEBHOOK = f"{API}/payments/webhooks/fake"
AMOUNT, FEE, SELLER = 1_500_000, 150_000, 1_350_000  # the basic package


async def _post_event(client: AsyncClient, event: dict[str, Any], **sign: Any) -> Any:
    body, headers = fake.sign(event, **sign)
    return await client.post(WEBHOOK, content=body, headers=headers)


async def _age(db: AsyncSession, order_id: int, **columns: Any) -> None:
    await db.execute(update(Order).where(Order.id == order_id).values(**columns))
    await db.commit()


async def _reconciles(db: AsyncSession) -> dict[str, int]:
    report = await ledger.reconcile(db)
    assert report.ok, report.problems
    return report.balances


async def test_pay_deliver_approve_payout(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    h = market.h
    order = await place_order(client, market, "pending_payment")
    assert order["escrow_status"] == "none"
    checkout = await client.post(f"{API}/orders/{order['id']}/checkout", headers=h["buyer"])
    again = await client.post(f"{API}/orders/{order['id']}/checkout", headers=h["buyer"])
    assert checkout.json()["id"] == again.json()["id"]  # resuming, not a second payment
    assert checkout.json()["checkout_url"].startswith(settings.FRONTEND_URL)

    paid = await client.post(
        f"{API}/payments/fake/{payment_id(checkout.json())}", json={}, headers=h["buyer"]
    )
    assert paid.json()["result"] == "order paid"
    active = (await client.get(f"{API}/orders/{order['id']}", headers=h["buyer"])).json()
    assert (active["status"], active["escrow_status"]) == ("active", "held")
    assert (await client.post(f"{API}/orders/{order['id']}/checkout", headers=h["buyer"])).status_code == 409
    assert (await _reconciles(db))[ledger.ESCROW] == -AMOUNT

    balance = (await client.get(f"{API}/payments/balance", headers=h["seller"])).json()
    assert (balance["in_escrow"], balance["available"]) == (SELLER, 0)

    await client.post(
        f"{API}/orders/{order['id']}/deliver", json={"delivery_message": "Done"}, headers=h["seller"]
    )
    await client.post(f"{API}/orders/{order['id']}/approve", headers=h["buyer"])
    balance = (await client.get(f"{API}/payments/balance", headers=h["seller"])).json()
    assert (balance["in_escrow"], balance["on_hold"], balance["available"]) == (0, SELLER, 0)

    # Inside the hold period nothing is paid out.
    assert await run_job("create_payouts", FakePaymentProvider()) == 0
    await _age(db, order["id"], completed_at=utcnow() - timedelta(days=settings.ESCROW_HOLD_DAYS + 1))
    balance = (await client.get(f"{API}/payments/balance", headers=h["seller"])).json()
    assert (balance["on_hold"], balance["available"]) == (0, SELLER)

    assert await run_job("create_payouts", FakePaymentProvider()) == 1
    assert await run_job("create_payouts", FakePaymentProvider()) == 0  # orders are taken
    assert (await client.get(f"{API}/payments/balance", headers=h["seller"])).json()[
        "pending_payouts"
    ] == SELLER
    await _reconciles(db)
    assert await run_job("send_payouts", FakePaymentProvider()) == 1

    payouts = (await client.get(f"{API}/payments/payouts", headers=h["seller"])).json()["items"]
    assert [(p["amount"], p["status"]) for p in payouts] == [(SELLER, "paid")]
    balances = await _reconciles(db)
    # What is left at the provider is exactly the platform's fee.
    assert balances[ledger.PROVIDER] == FEE
    assert balances[ledger.REVENUE] == -FEE
    assert balances.get(ledger.seller_payable(market.seller.id), 0) == 0


async def test_pay_dispute_partial_refund(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    h = market.h
    order = await place_order(client, market, "active")
    await client.post(
        f"{API}/orders/{order['id']}/deliver", json={"delivery_message": "Done"}, headers=h["seller"]
    )
    await client.post(
        f"{API}/orders/{order['id']}/dispute", json={"reason": "Half missing"}, headers=h["buyer"]
    )
    dispute = (await client.get(f"{API}/admin/disputes", headers=h["admin"])).json()["items"][0]
    resolved = await client.post(
        f"{API}/admin/disputes/{dispute['id']}/resolve",
        json={"outcome": "partial", "resolution": "Half delivered", "refund_amount": 600_000},
        headers=h["admin"],
    )
    assert resolved.status_code == 200, resolved.text
    balances = await _reconciles(db)
    assert balances[ledger.REFUNDS_PENDING] == -600_000

    assert await run_job("send_refunds", FakePaymentProvider()) == 1
    refund = (await db.execute(select(Refund))).scalar_one()
    assert (refund.status, refund.provider_refund_id) == ("succeeded", f"fake_refund_refund-{refund.id}")
    balances = await _reconciles(db)
    kept = AMOUNT - 600_000  # 900,000: fee 90,000, seller 810,000
    assert balances[ledger.REVENUE] == -90_000
    assert balances[ledger.seller_payable(market.seller.id)] == -810_000
    assert balances[ledger.PROVIDER] == kept
    notified = (
        await db.execute(select(Notification.type).where(Notification.user_id == market.buyer.id))
    ).scalars()
    assert "refund_sent" in list(notified)


async def test_cancelling_a_paid_order_refunds_it(
    client: AsyncClient, market: Market, db: AsyncSession
) -> None:
    order = await place_order(client, market, "active")
    cancelled = await client.post(
        f"{API}/orders/{order['id']}/cancel", json={"reason": "Too busy"}, headers=market.h["seller"]
    )
    assert cancelled.json()["escrow_status"] == "refunded"
    await run_job("send_refunds", FakePaymentProvider())
    balances = await _reconciles(db)
    assert balances[ledger.PROVIDER] == 0 and balances[ledger.ESCROW] == 0


async def test_webhook_security(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    order = await place_order(client, market, "pending_payment")
    checkout = (await client.post(f"{API}/orders/{order['id']}/checkout", headers=market.h["buyer"])).json()
    pid = payment_id(checkout)
    good = fake.event("payment.succeeded", pid, amount=AMOUNT, currency=settings.CURRENCY)

    forged = await _post_event(client, good, secret="not-the-real-secret-at-all-0123456789")
    assert forged.status_code == 400
    stale = await _post_event(client, good, timestamp=int(utcnow().timestamp()) - 3600)
    assert stale.status_code == 400
    unsigned = await client.post(WEBHOOK, json=good)
    assert unsigned.status_code == 400
    assert (await client.post(f"{API}/payments/webhooks/other", json=good)).status_code == 404

    wrong_amount = fake.event("payment.succeeded", pid, amount=1, currency=settings.CURRENCY)
    mismatch = await _post_event(client, wrong_amount)
    assert mismatch.json()["result"].startswith("error: amount mismatch")
    still = (await client.get(f"{API}/orders/{order['id']}", headers=market.h["buyer"])).json()
    assert still["status"] == "pending_payment"

    first = await _post_event(client, good)
    assert first.json()["result"] == "order paid"
    replay = await _post_event(client, good)  # same event id
    assert replay.json()["result"] == "duplicate"
    redelivered = await _post_event(client, {**good, "id": "evt_other"})  # new id, same payment
    assert redelivered.json()["result"] == "already applied"
    balances = await _reconciles(db)
    assert balances[ledger.PROVIDER] == AMOUNT  # captured once


async def test_failed_payment_can_be_retried(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    order = await place_order(client, market, "pending_payment")
    first = await pay(client, market, order["id"], outcome="failed")
    types = (
        await db.execute(select(Notification.type).where(Notification.user_id == market.buyer.id))
    ).scalars()
    assert "payment_failed" in list(types)
    second = await pay(client, market, order["id"])
    assert second["id"] != first["id"]
    statuses = (await db.execute(select(Payment.status).order_by(Payment.id))).scalars().all()
    assert statuses == ["failed", "succeeded"]


async def test_payment_after_expiry_is_refunded(
    client: AsyncClient, market: Market, db: AsyncSession
) -> None:
    order = await place_order(client, market, "pending_payment")
    checkout = (await client.post(f"{API}/orders/{order['id']}/checkout", headers=market.h["buyer"])).json()
    await _age(
        db, order["id"], created_at=utcnow() - timedelta(hours=settings.PAYMENT_PENDING_EXPIRE_HOURS + 1)
    )
    assert await run_job("expire_unpaid_orders", FakePaymentProvider()) == 1
    expired = (await client.get(f"{API}/orders/{order['id']}", headers=market.h["buyer"])).json()
    assert (expired["status"], expired["cancellation_reason"]) == ("cancelled", "Not paid in time")

    # The buyer's bank confirms the payment anyway, after the order expired.
    late = await _post_event(
        client,
        fake.event("payment.succeeded", payment_id(checkout), amount=AMOUNT, currency=settings.CURRENCY),
    )
    assert late.json()["result"] == "refunding late payment"
    await _reconciles(db)
    await run_job("send_refunds", FakePaymentProvider())
    balances = await _reconciles(db)
    assert balances[ledger.PROVIDER] == 0


async def test_refund_retries_then_needs_a_person(
    client: AsyncClient, market: Market, db: AsyncSession
) -> None:
    order = await place_order(client, market, "active")
    await client.post(f"{API}/orders/{order['id']}/cancel", json={"reason": "No"}, headers=market.h["seller"])
    down = FakePaymentProvider()
    down.fail_refunds = True
    for _ in range(settings.PAYMENT_MAX_ATTEMPTS):
        await run_job("send_refunds", down)
    refund = (await db.execute(select(Refund))).scalar_one()
    assert (refund.status, refund.attempts) == ("failed", settings.PAYMENT_MAX_ATTEMPTS)
    await _reconciles(db)  # the money is still owed in refunds_pending

    failed = await client.get(
        f"{API}/admin/finance/refunds", params={"status": "failed"}, headers=market.h["admin"]
    )
    assert [r["id"] for r in failed.json()["items"]] == [refund.id]
    retry = await client.post(f"{API}/admin/finance/refunds/{refund.id}/retry", headers=market.h["admin"])
    assert retry.json()["status"] == "pending"
    assert await run_job("send_refunds", FakePaymentProvider()) == 1
    assert (await client.get(f"{API}/admin/finance/reconcile", headers=market.h["admin"])).json()[
        "ok"
    ] is True


async def test_failed_payout_returns_money_to_balance(
    client: AsyncClient, market: Market, db: AsyncSession
) -> None:
    order = await place_order(client, market, "delivered")
    await client.post(f"{API}/orders/{order['id']}/approve", headers=market.h["buyer"])
    await _age(db, order["id"], completed_at=utcnow() - timedelta(days=settings.ESCROW_HOLD_DAYS + 1))
    await run_job("create_payouts", FakePaymentProvider())
    down = FakePaymentProvider()
    down.fail_payouts = True
    for _ in range(settings.PAYMENT_MAX_ATTEMPTS):
        await run_job("send_payouts", down)
    payout = (await db.execute(select(Payout))).scalar_one()
    assert payout.status == "failed"
    assert (await db.scalar(select(Order.payout_id).where(Order.id == order["id"]))) is None
    balances = await _reconciles(db)
    assert balances[ledger.seller_payable(market.seller.id)] == -SELLER
    # The next run creates a fresh payout for the same orders.
    assert await run_job("create_payouts", FakePaymentProvider()) == 1
    assert await run_job("send_payouts", FakePaymentProvider()) == 1
    await _reconciles(db)


async def test_order_timeouts(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    delivered = await place_order(client, market, "active")
    await client.post(
        f"{API}/orders/{delivered['id']}/deliver",
        json={"delivery_message": "Done"},
        headers=market.h["seller"],
    )
    late = await place_order(client, market, "active")

    assert await run_job("auto_complete_orders", FakePaymentProvider()) == 0
    await _age(db, delivered["id"], delivered_at=utcnow() - timedelta(days=settings.AUTO_RELEASE_DAYS + 1))
    assert await run_job("auto_complete_orders", FakePaymentProvider()) == 1
    done = (await client.get(f"{API}/orders/{delivered['id']}", headers=market.h["buyer"])).json()
    assert (done["status"], done["escrow_status"]) == ("completed", "released")

    await _age(db, late["id"], delivery_deadline=utcnow() - timedelta(hours=1))
    assert await run_job("notify_late_orders", FakePaymentProvider()) == 1
    assert await run_job("notify_late_orders", FakePaymentProvider()) == 0  # once only
    await _reconciles(db)
    assert await run_job("reconcile_books", FakePaymentProvider()) == 0


async def test_reconciliation_spots_tampering(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    order = await place_order(client, market, "active")
    await _age(db, order["id"], escrow_status="RELEASED")  # bypasses the ledger
    report = await ledger.reconcile(db)
    assert not report.ok
    assert any("platform:escrow" in p for p in report.problems)
    assert (await run_job("reconcile_books", FakePaymentProvider()) or 0) > 0
    alerts = (
        await db.execute(select(Notification.type).where(Notification.user_id == market.admin.id))
    ).scalars()
    assert "reconciliation_failed" in list(alerts)


async def test_jobs_do_not_run_twice_at_once() -> None:
    import zlib

    key = zlib.crc32(b"usta-job:send_refunds")
    async with engine.connect() as other_worker:
        await other_worker.execute(text("SELECT pg_advisory_lock(:k)"), {"k": key})
        assert await run_job("send_refunds", FakePaymentProvider()) is None
        await other_worker.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
        await other_worker.commit()
    assert await run_job("send_refunds", FakePaymentProvider()) == 0


@pytest.mark.parametrize("journal", [[("platform:provider", 100), ("platform:escrow", -99)]])
async def test_unbalanced_journals_are_refused(db: AsyncSession, journal: list[tuple[str, int]]) -> None:
    with pytest.raises(ledger.UnbalancedJournal):
        await ledger.post(db, journal, currency=settings.CURRENCY, description="bad")

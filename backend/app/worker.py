"""Background jobs: order timeouts, refunds, payouts and the daily reconciliation.

    venv/bin/python -m app.worker              # run every job on its schedule, forever
    venv/bin/python -m app.worker run <job>    # run one job once (for cron or debugging)
    venv/bin/python -m app.worker list

Several worker processes may run: a job's row in `job_runs` says when it last started, and only
the process that moves it forward runs the job. An advisory lock also keeps a job started by hand
from overlapping. Each item is handled in its own transaction, so one bad item does not block the
rest. Where no process may run permanently, the API calls `run_due_jobs` instead (see
app/api/jobs_on_traffic.py).
"""

import argparse
import asyncio
import logging
import zlib
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import ledger
from app.application import media as media_service
from app.application import orders as order_service
from app.application import payments as payment_service
from app.application.notifications import notify
from app.application.orders import OrderError
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.sentry import init_sentry
from app.db.session import async_session_maker, engine
from app.domain.marketplace import EscrowStatus, Order, OrderStatus
from app.domain.operations import ErrorEvent, JobRun, RateLimitWindow
from app.domain.payments import Payment, Payout, PayoutStatus, Refund, RefundStatus
from app.domain.user import RefreshToken, User, UserRole, UserToken
from app.infrastructure.payments import get_payment_provider
from app.infrastructure.payments.base import PaymentProvider, ProviderResult
from app.utils.time import utcnow

logger = logging.getLogger("app.worker")

Job = Callable[[PaymentProvider], Awaitable[int]]


async def _ids(query: object) -> list[int]:
    async with async_session_maker() as db:
        return list((await db.execute(query)).scalars().all())  # type: ignore[call-overload]


async def _for_each_order(ids: list[int], action: Callable[[AsyncSession, Order], Awaitable[None]]) -> int:
    done = 0
    for order_id in ids:
        async with async_session_maker() as db:
            order = await order_service.lock_order(db, order_id)
            if order is None:
                continue
            try:
                await action(db, order)
            except OrderError:
                await db.rollback()  # the order moved on since we looked; nothing to do
                continue
            await db.commit()
            done += 1
    return done


async def expire_unpaid_orders(provider: PaymentProvider) -> int:
    cutoff = utcnow() - timedelta(hours=settings.PAYMENT_PENDING_EXPIRE_HOURS)
    ids = await _ids(
        select(Order.id).where(Order.status == OrderStatus.PENDING_PAYMENT, Order.created_at <= cutoff)
    )
    return await _for_each_order(ids, order_service.expire)


async def auto_complete_orders(provider: PaymentProvider) -> int:
    cutoff = utcnow() - timedelta(days=settings.AUTO_RELEASE_DAYS)
    ids = await _ids(
        select(Order.id).where(Order.status == OrderStatus.DELIVERED, Order.delivered_at <= cutoff)
    )
    return await _for_each_order(ids, order_service.auto_complete)


async def notify_late_orders(provider: PaymentProvider) -> int:
    ids = await _ids(
        select(Order.id).where(
            Order.status.in_([OrderStatus.ACTIVE, OrderStatus.REVISION]),
            Order.delivery_deadline <= utcnow(),
            Order.late_notified_at.is_(None),
        )
    )

    async def tell(db: AsyncSession, order: Order) -> None:
        if order.late_notified_at is not None:
            return
        order.late_notified_at = utcnow()
        for user_id, message in (
            (
                order.buyer_id,
                f"Order #{order.id} is past its deadline. You can wait or cancel for a full refund.",
            ),
            (
                order.seller_id,
                f"Order #{order.id} is past its deadline. Deliver soon or the buyer may cancel.",
            ),
        ):
            notify(
                db,
                user_id=user_id,
                type="order_late_buyer" if user_id == order.buyer_id else "order_late_seller",
                title="Order Is Late",
                message=message,
                params={"order": order.id},
                entity_type="order",
                entity_id=order.id,
                action_url=f"/orders/{order.id}",
            )

    return await _for_each_order(ids, tell)


async def send_refunds(provider: PaymentProvider) -> int:
    """Ask the provider to send each decided refund. Retries until PAYMENT_MAX_ATTEMPTS."""
    ids = await _ids(
        select(Refund.id)
        .where(Refund.status == RefundStatus.PENDING, Refund.provider_refund_id.is_(None))
        .order_by(Refund.id)
    )
    sent = 0
    for refund_id in ids:
        async with async_session_maker() as db:
            refund = (
                await db.execute(
                    select(Refund).where(Refund.id == refund_id).with_for_update(skip_locked=True)
                )
            ).scalar_one_or_none()
            if refund is None or refund.status != RefundStatus.PENDING or refund.provider_refund_id:
                continue
            payment = await db.get(Payment, refund.payment_id)
            assert payment is not None
            try:
                result = await provider.refund(
                    provider_payment_id=payment.provider_payment_id,
                    amount=refund.amount,
                    currency=refund.currency,
                    idempotency_key=f"refund-{refund.id}",
                )
            except Exception as exc:  # network errors and the like: retry later
                payment_service.refund_attempt_failed(refund, repr(exc))
            else:
                if result.status == "succeeded":
                    await payment_service.settle_refund(db, refund, result.provider_id)
                    sent += 1
                elif result.status == "pending":
                    refund.provider_refund_id = result.provider_id  # a webhook settles it
                else:
                    payment_service.refund_attempt_failed(refund, result.error or "refused")
            await db.commit()
    return sent


async def create_payouts(provider: PaymentProvider) -> int:
    """Group each seller's completed orders past the hold period into one payout."""
    cutoff = utcnow() - timedelta(days=settings.ESCROW_HOLD_DAYS)
    eligible = (
        Order.escrow_status.in_([EscrowStatus.RELEASED, EscrowStatus.PARTIAL_REFUND]),
        Order.payout_id.is_(None),
        Order.completed_at <= cutoff,
        Order.seller_amount > 0,
    )
    async with async_session_maker() as db:
        rows = await db.execute(
            select(Order.seller_id, Order.currency)
            .where(*eligible)
            .group_by(Order.seller_id, Order.currency)
            .having(func.sum(Order.seller_amount) >= settings.PAYOUT_MIN_AMOUNT)
        )
        sellers = rows.all()
    created = 0
    for seller_id, currency in sellers:
        async with async_session_maker() as db:
            orders = (
                (
                    await db.execute(
                        select(Order)
                        .where(*eligible, Order.seller_id == seller_id, Order.currency == currency)
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )
            amount = sum(o.seller_amount for o in orders)
            if amount < settings.PAYOUT_MIN_AMOUNT:
                continue
            payout = Payout(seller_id=seller_id, amount=amount, currency=currency)
            db.add(payout)
            await db.flush()
            for order in orders:
                order.payout_id = payout.id
            await ledger.payout_created(db, payout)
            await db.commit()
            created += 1
    return created


async def send_payouts(provider: PaymentProvider) -> int:
    ids = await _ids(
        select(Payout.id)
        .where(Payout.status == PayoutStatus.PENDING, Payout.provider_payout_id.is_(None))
        .order_by(Payout.id)
    )
    sent = 0
    for payout_id in ids:
        async with async_session_maker() as db:
            payout = (
                await db.execute(
                    select(Payout).where(Payout.id == payout_id).with_for_update(skip_locked=True)
                )
            ).scalar_one_or_none()
            if payout is None or payout.status != PayoutStatus.PENDING or payout.provider_payout_id:
                continue
            try:
                result = await provider.payout(
                    seller_id=payout.seller_id,
                    amount=payout.amount,
                    currency=payout.currency,
                    idempotency_key=f"payout-{payout.id}",
                )
            except Exception as exc:  # network errors and the like: retry later
                result = ProviderResult(provider_id="", status="failed", error=repr(exc))
            if result.status == "succeeded":
                await payment_service.settle_payout(db, payout, result.provider_id)
                sent += 1
            elif result.status == "pending":
                payout.provider_payout_id = result.provider_id  # a webhook settles it
            else:
                payout.attempts += 1
                payout.last_error = (result.error or "refused")[:1000]
                if payout.attempts >= settings.PAYMENT_MAX_ATTEMPTS:
                    await payment_service.fail_payout(db, payout, payout.last_error)
            await db.commit()
    return sent


async def reconcile_books(provider: PaymentProvider) -> int:
    """Compare the ledger with the orders, refunds and payouts; alert admins on a mismatch.

    TODO(launch): also compare captured payments, refunds and payouts with the provider's
    settlement report once a real provider is connected.
    """
    async with async_session_maker() as db:
        report = await ledger.reconcile(db)
        if report.ok:
            logger.info("Reconciliation OK: %s", report.balances)
            return 0
        logger.error("Reconciliation found %s problem(s): %s", len(report.problems), report.problems)
        admins = (await db.execute(select(User.id).where(User.role == UserRole.ADMIN))).scalars().all()
        for admin_id in admins:
            notify(
                db,
                user_id=admin_id,
                type="reconciliation_failed",
                title="Books Do Not Balance",
                message="; ".join(report.problems)[:1000],
                params={"count": len(report.problems)},
                action_url="/admin/finance",
            )
        await db.commit()
        return len(report.problems)


async def delete_unused_media(provider: PaymentProvider) -> int:
    """Delete uploads nothing refers to a day after upload (abandoned forms, replaced images)."""
    async with async_session_maker() as db:
        count = await media_service.delete_unused(db)
        await db.commit()
        return count


async def clean_up(provider: PaymentProvider) -> int:
    """Delete records that have served their purpose: spent rate-limit counters, sign-in and email
    tokens a month past their expiry, and errors not seen for a month."""
    now = utcnow()
    month_ago = now - timedelta(days=30)
    deleted = 0
    async with async_session_maker() as db:
        for old in (
            delete(RateLimitWindow).where(RateLimitWindow.expires_at < now),
            delete(RefreshToken).where(RefreshToken.expires_at < month_ago),
            delete(UserToken).where(UserToken.expires_at < month_ago),
            delete(ErrorEvent).where(ErrorEvent.last_seen_at < month_ago),
        ):
            deleted += cast(CursorResult[Any], await db.execute(old)).rowcount
        await db.commit()
    return deleted


# name -> (job, seconds between runs)
JOBS: dict[str, tuple[Job, int]] = {
    "expire_unpaid_orders": (expire_unpaid_orders, 600),
    "auto_complete_orders": (auto_complete_orders, 600),
    "notify_late_orders": (notify_late_orders, 900),
    "send_refunds": (send_refunds, 120),
    "create_payouts": (create_payouts, 6 * 3600),
    "send_payouts": (send_payouts, 300),
    "reconcile_books": (reconcile_books, 24 * 3600),
    "delete_unused_media": (delete_unused_media, 3600),
    "clean_up": (clean_up, 6 * 3600),
}


async def run_job(name: str, provider: PaymentProvider | None = None) -> int | None:
    """Run one job unless another process is already running it, and note how it went in
    `job_runs`. Returns None if skipped."""
    job, _ = JOBS[name]
    key = zlib.crc32(f"usta-job:{name}".encode())
    async with engine.connect() as lock_conn:
        got = (await lock_conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key})).scalar_one()
        if not got:
            return None
        started = utcnow()
        try:
            result = await job(provider or get_payment_provider())
        except Exception as exc:
            await _note_run(name, started, ok=False, error=repr(exc)[:1000])
            raise
        else:
            await _note_run(name, started, ok=True, result=result)
            return result
        finally:
            await lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
            await lock_conn.commit()


async def _note_run(name: str, started: datetime, **outcome: Any) -> None:
    values = {
        "started_at": started,
        "finished_at": utcnow(),
        "ok": None,
        "result": None,
        "error": None,
        **outcome,
    }
    async with async_session_maker() as db:
        await db.execute(
            insert(JobRun)
            .values(name=name, **values)
            .on_conflict_do_update(index_elements=[JobRun.name], set_=values)
        )
        await db.commit()


async def _claim(name: str, interval: int) -> bool:
    """Move the job's start time to now if it is due. True for exactly one caller."""
    now = utcnow()
    async with async_session_maker() as db:
        await db.execute(
            insert(JobRun)
            .values(name=name, started_at=now - timedelta(seconds=interval))
            .on_conflict_do_nothing(index_elements=[JobRun.name])
        )
        claimed = await db.scalar(
            update(JobRun)
            .where(JobRun.name == name, JobRun.started_at <= now - timedelta(seconds=interval))
            .values(started_at=now)
            .returning(JobRun.name)
        )
        await db.commit()
        return claimed is not None


async def run_due_jobs() -> dict[str, int | None]:
    """Run every job whose interval has passed since it last started. Failures are logged and
    recorded, never raised. Returns what each finished job reported."""
    done: dict[str, int | None] = {}
    try:
        async with async_session_maker() as db:
            started = {name: at for name, at in (await db.execute(select(JobRun.name, JobRun.started_at)))}
        now = utcnow()
        for name, (_, interval) in JOBS.items():
            last = started.get(name)
            if last is not None and last > now - timedelta(seconds=interval):
                continue
            if not await _claim(name, interval):
                continue
            try:
                done[name] = await run_job(name)
                if done[name]:
                    logger.info("%s: %s", name, done[name])
            except Exception:
                logger.exception("Job %s failed", name)
    except Exception:
        logger.exception("Could not look for due jobs")
    return done


async def run_forever() -> None:
    while True:
        await run_due_jobs()
        await asyncio.sleep(10)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    sub = parser.add_subparsers(dest="command")
    run = sub.add_parser("run", help="run one job once")
    run.add_argument("job", choices=sorted(JOBS))
    sub.add_parser("list", help="list jobs and their intervals")
    args = parser.parse_args(argv)
    configure_logging(settings.log_format, settings.LOG_LEVEL)
    init_sentry()

    if args.command == "list":
        for name, (_, interval) in JOBS.items():
            print(f"{name:24} every {interval // 60} min")
        return

    async def go() -> None:
        try:
            if args.command == "run":
                print(f"{args.job}: {await run_job(args.job)}")
            else:
                await run_forever()
        finally:
            await engine.dispose()

    asyncio.run(go())


if __name__ == "__main__":
    main()

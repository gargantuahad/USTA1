"""The order state machine and the money movements that go with each transition.

Every state change goes through `apply()`, which checks the transition table below. Callers
must hold a row lock on the order (`lock_order`), so two concurrent requests (say, approve and
cancel) cannot both act on the same starting state.

Money here is still bookkeeping only: Phase 3 connects a payment provider and a ledger.
"""

import enum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.strategy_options import _AbstractLoad

from app.application.notifications import notify
from app.core.config import settings
from app.domain.marketplace import (
    Dispute,
    DisputeOutcome,
    DisputeStatus,
    EscrowStatus,
    Gig,
    Message,
    Order,
    OrderStatus,
    Transaction,
)
from app.domain.user import User, UserRole
from app.utils.time import utcnow


class Actor(enum.StrEnum):
    BUYER = "buyer"
    SELLER = "seller"
    ADMIN = "admin"
    SYSTEM = "system"  # payment webhooks and scheduled jobs (Phase 3)


class Action(enum.StrEnum):
    CONFIRM_PAYMENT = "confirm_payment"
    DELIVER = "deliver"
    REQUEST_REVISION = "request_revision"
    APPROVE = "approve"
    AUTO_COMPLETE = "auto_complete"
    CANCEL = "cancel"
    DISPUTE = "dispute"
    RESOLVE_DISPUTE = "resolve_dispute"


S = OrderStatus
IN_PROGRESS = frozenset({S.ACTIVE, S.DELIVERED, S.REVISION})

# (action, actor) -> (allowed starting states, resulting state).
# RESOLVE_DISPUTE's result depends on the outcome, so its target is None here.
TRANSITIONS: dict[tuple[Action, Actor], tuple[frozenset[OrderStatus], OrderStatus | None]] = {
    (Action.CONFIRM_PAYMENT, Actor.SYSTEM): (frozenset({S.PENDING}), S.ACTIVE),
    (Action.DELIVER, Actor.SELLER): (frozenset({S.ACTIVE, S.REVISION}), S.DELIVERED),
    (Action.REQUEST_REVISION, Actor.BUYER): (frozenset({S.DELIVERED}), S.REVISION),
    (Action.APPROVE, Actor.BUYER): (frozenset({S.DELIVERED}), S.COMPLETED),
    (Action.AUTO_COMPLETE, Actor.SYSTEM): (frozenset({S.DELIVERED}), S.COMPLETED),
    # The buyer may cancel before payment, or once the seller has missed the deadline.
    (Action.CANCEL, Actor.BUYER): (frozenset({S.PENDING, S.ACTIVE}), S.CANCELLED),
    # The seller may decline the order any time before delivering.
    (Action.CANCEL, Actor.SELLER): (frozenset({S.PENDING, S.ACTIVE}), S.CANCELLED),
    (Action.CANCEL, Actor.ADMIN): (frozenset({S.PENDING}) | IN_PROGRESS, S.CANCELLED),
    # Once work is delivered, neither side can walk away alone: they open a dispute instead.
    (Action.DISPUTE, Actor.BUYER): (IN_PROGRESS, S.DISPUTED),
    (Action.DISPUTE, Actor.SELLER): (IN_PROGRESS, S.DISPUTED),
    (Action.RESOLVE_DISPUTE, Actor.ADMIN): (frozenset({S.DISPUTED}), None),
}


class OrderError(Exception):
    """A request the order cannot accept. `forbidden` means the actor may never do this."""

    def __init__(self, detail: str, *, forbidden: bool = False) -> None:
        super().__init__(detail)
        self.detail = detail
        self.forbidden = forbidden


def allowed_actions(order: Order, actor: Actor) -> list[Action]:
    return [a for (a, who), (src, _) in TRANSITIONS.items() if who == actor and order.status in src]


def apply(order: Order, action: Action, actor: Actor, target: OrderStatus | None = None) -> None:
    rule = TRANSITIONS.get((action, actor))
    if rule is None:
        raise OrderError(f"A {actor} cannot {action.replace('_', ' ')} an order", forbidden=True)
    sources, default_target = rule
    if order.status not in sources:
        raise OrderError(f"Cannot {action.replace('_', ' ')} an order that is {order.status}")
    new_status = target or default_target
    assert new_status is not None
    order.status = new_status


def order_load_options() -> list[_AbstractLoad]:
    return [
        selectinload(Order.gig).selectinload(Gig.images),
        selectinload(Order.package),
        selectinload(Order.buyer).selectinload(User.profile),
        selectinload(Order.seller).selectinload(User.profile),
    ]


async def lock_order(db: AsyncSession, order_id: int) -> Order | None:
    """Load the order with SELECT ... FOR UPDATE; the lock is held until commit or rollback."""
    result = await db.execute(
        select(Order)
        .options(*order_load_options())
        .where(Order.id == order_id)
        .with_for_update(of=Order)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


def actor_for(order: Order, user: User) -> Actor:
    if user.id == order.buyer_id:
        return Actor.BUYER
    if user.id == order.seller_id:
        return Actor.SELLER
    if user.role == UserRole.ADMIN:
        return Actor.ADMIN
    raise OrderError("Not a party to this order", forbidden=True)


def fee_for(amount: int) -> int:
    return amount * settings.PLATFORM_FEE_PERCENT // 100


def _order_url(order: Order) -> str:
    return f"/orders/{order.id}"


def _notify_order(db: AsyncSession, order: Order, user_id: int, type: str, title: str, message: str) -> None:
    notify(
        db,
        user_id=user_id,
        type=type,
        title=title,
        message=message,
        entity_type="order",
        entity_id=order.id,
        action_url=_order_url(order),
    )


def _record(
    db: AsyncSession, order: Order, *, user_id: int, amount: int, kind: str, status: EscrowStatus
) -> None:
    db.add(
        Transaction(
            order_id=order.id,
            user_id=user_id,
            amount=amount,
            currency=order.currency,
            status=status,
            type=kind,
            description=f"{kind.capitalize()} for order #{order.id}",
            processed_at=utcnow(),
        )
    )


def _complete(db: AsyncSession, order: Order) -> None:
    order.completed_at = utcnow()
    order.escrow_status = EscrowStatus.RELEASED
    _record(
        db,
        order,
        user_id=order.seller_id,
        amount=order.seller_amount,
        kind="release",
        status=EscrowStatus.RELEASED,
    )
    if order.seller.profile is not None:
        order.seller.profile.completed_orders += 1


# --- Actions -------------------------------------------------------------------------------


def deliver(db: AsyncSession, order: Order, user: User, message: str, attachments: list[str]) -> None:
    apply(order, Action.DELIVER, actor_for(order, user))
    order.delivered_at = utcnow()
    db.add(
        Message(
            order_id=order.id,
            sender_id=order.seller_id,
            receiver_id=order.buyer_id,
            content=message,
            attachments=attachments,
        )
    )
    _notify_order(
        db,
        order,
        order.buyer_id,
        "order_delivered",
        "Order Delivered",
        f"Your order for '{order.gig.title}' has been delivered",
    )


def request_revision(
    db: AsyncSession, order: Order, user: User, message: str, attachments: list[str]
) -> None:
    actor = actor_for(order, user)
    if actor == Actor.BUYER and order.status == S.DELIVERED and order.revision_count >= order.max_revisions:
        raise OrderError("No revisions left on this package")
    apply(order, Action.REQUEST_REVISION, actor)
    order.revision_count += 1
    db.add(
        Message(
            order_id=order.id,
            sender_id=order.buyer_id,
            receiver_id=order.seller_id,
            content=f"Revision requested: {message}",
            attachments=attachments,
        )
    )
    _notify_order(
        db,
        order,
        order.seller_id,
        "revision_requested",
        "Revision Requested",
        f"Buyer requested revision for order '{order.gig.title}'",
    )


def approve(db: AsyncSession, order: Order, user: User) -> None:
    apply(order, Action.APPROVE, actor_for(order, user))
    _complete(db, order)
    _notify_order(
        db,
        order,
        order.seller_id,
        "order_completed",
        "Order Completed",
        f"Order for '{order.gig.title}' has been completed and payment released",
    )


def cancel(db: AsyncSession, order: Order, user: User, reason: str) -> None:
    actor = actor_for(order, user)
    if actor == Actor.BUYER and order.status == S.ACTIVE:
        deadline = order.delivery_deadline
        if deadline is None or deadline > utcnow():
            raise OrderError("A paid order can be cancelled by the buyer only after the delivery deadline")
    was_paid = order.status != S.PENDING
    apply(order, Action.CANCEL, actor)
    order.cancelled_at = utcnow()
    order.cancellation_reason = reason
    if order.escrow_status == EscrowStatus.HELD:
        order.escrow_status = EscrowStatus.REFUNDED
        # Before payment nothing was taken, so there is nothing to record.
        if was_paid:
            _record(
                db,
                order,
                user_id=order.buyer_id,
                amount=order.amount,
                kind="refund",
                status=EscrowStatus.REFUNDED,
            )
    for party in {order.buyer_id, order.seller_id} - {user.id}:
        _notify_order(
            db,
            order,
            party,
            "order_cancelled",
            "Order Cancelled",
            f"Order for '{order.gig.title}' has been cancelled",
        )


async def open_dispute(db: AsyncSession, order: Order, user: User, reason: str) -> Dispute:
    actor = actor_for(order, user)
    if actor == Actor.ADMIN:
        raise OrderError("Admins resolve disputes; they do not open them", forbidden=True)
    apply(order, Action.DISPUTE, actor)
    dispute = Dispute(order_id=order.id, initiator_id=user.id, reason=reason, status=DisputeStatus.OPEN)
    db.add(dispute)
    await db.flush()  # assigns dispute.id for the notifications

    other = order.seller_id if actor == Actor.BUYER else order.buyer_id
    _notify_order(
        db, order, other, "dispute_opened", "Dispute Opened", f"A dispute was opened on order #{order.id}"
    )
    admin_ids = await db.execute(select(User.id).where(User.role == UserRole.ADMIN))
    for admin_id in admin_ids.scalars().all():
        notify(
            db,
            user_id=admin_id,
            type="dispute_opened",
            title="New Dispute Opened",
            message=f"Dispute opened for order #{order.id}: {reason[:100]}",
            entity_type="dispute",
            entity_id=dispute.id,
            action_url=f"/admin/disputes/{dispute.id}",
        )
    return dispute


async def resolve_dispute(
    db: AsyncSession,
    order: Order,
    dispute: Dispute,
    admin: User,
    outcome: DisputeOutcome,
    resolution: str,
    refund_amount: int | None = None,
) -> None:
    if dispute.status != DisputeStatus.OPEN:
        raise OrderError("Dispute is already resolved")
    now = utcnow()
    if outcome == DisputeOutcome.REFUND:
        apply(order, Action.RESOLVE_DISPUTE, Actor.ADMIN, target=S.CANCELLED)
        order.cancelled_at = now
        order.cancellation_reason = f"Dispute resolved: {resolution}"
        order.escrow_status = EscrowStatus.REFUNDED
        _record(
            db,
            order,
            user_id=order.buyer_id,
            amount=order.amount,
            kind="refund",
            status=EscrowStatus.REFUNDED,
        )
        refund_amount = order.amount
    elif outcome == DisputeOutcome.RELEASE:
        apply(order, Action.RESOLVE_DISPUTE, Actor.ADMIN, target=S.COMPLETED)
        _complete(db, order)
        refund_amount = 0
    else:
        if refund_amount is None or not 0 < refund_amount < order.amount:
            raise OrderError("A partial refund must be more than 0 and less than the order amount")
        apply(order, Action.RESOLVE_DISPUTE, Actor.ADMIN, target=S.COMPLETED)
        kept = order.amount - refund_amount
        order.platform_fee = fee_for(kept)
        order.seller_amount = kept - order.platform_fee
        order.completed_at = now
        order.escrow_status = EscrowStatus.PARTIAL_REFUND
        _record(
            db,
            order,
            user_id=order.buyer_id,
            amount=refund_amount,
            kind="refund",
            status=EscrowStatus.PARTIAL_REFUND,
        )
        _record(
            db,
            order,
            user_id=order.seller_id,
            amount=order.seller_amount,
            kind="release",
            status=EscrowStatus.RELEASED,
        )
        if order.seller.profile is not None:
            order.seller.profile.completed_orders += 1

    dispute.status = DisputeStatus.RESOLVED
    dispute.outcome = outcome
    dispute.refund_amount = refund_amount
    dispute.resolution = resolution
    dispute.resolved_by = admin.id
    dispute.resolved_at = now
    for party in (order.buyer_id, order.seller_id):
        _notify_order(
            db,
            order,
            party,
            "dispute_resolved",
            "Dispute Resolved",
            f"The dispute on order #{order.id} was resolved: {outcome}",
        )

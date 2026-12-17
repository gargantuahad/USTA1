from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.strategy_options import _AbstractLoad

from app.api.deps import CurrentUser, DbSession
from app.api.v1.serializers import display_name
from app.application.notifications import notify
from app.core.config import settings
from app.domain.marketplace import (
    Dispute,
    EscrowStatus,
    Gig,
    GigStatus,
    Message,
    Order,
    OrderStatus,
    Transaction,
)
from app.domain.user import User, UserRole
from app.schemas.order import (
    OrderCancellationRequest,
    OrderCreate,
    OrderDeliveryRequest,
    OrderDisputeRequest,
    OrderListItem,
    OrderResponse,
    OrderRevisionRequest,
    OrderSearchFilters,
    OrderSearchResponse,
    OrderUpdate,
)
from app.utils.time import utcnow

router = APIRouter()


def _order_options() -> list[_AbstractLoad]:
    return [
        selectinload(Order.gig).selectinload(Gig.images),
        selectinload(Order.package),
        selectinload(Order.buyer).selectinload(User.profile),
        selectinload(Order.seller).selectinload(User.profile),
    ]


async def _load_order(db: DbSession, order_id: int) -> Order:
    result = await db.execute(
        select(Order)
        .options(*_order_options())
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


def _ensure_party(order: Order, user: User, *, allow_admin: bool = True) -> None:
    if user.id in (order.buyer_id, order.seller_id):
        return
    if allow_admin and user.role == UserRole.ADMIN:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")


def _order_url(order: Order) -> str:
    return f"/orders/{order.id}"


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(order_data: OrderCreate, current_user: CurrentUser, db: DbSession) -> Order:
    result = await db.execute(
        select(Gig)
        .options(selectinload(Gig.packages))
        .where(Gig.id == order_data.gig_id, Gig.status == GigStatus.ACTIVE)
    )
    gig = result.scalar_one_or_none()
    if gig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found or not active")

    package = next((p for p in gig.packages if p.id == order_data.package_id and p.is_active), None)
    if package is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Package not found or not active")
    if gig.seller_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot buy your own gig")

    # Integer arithmetic only: amounts are in the smallest currency unit.
    platform_fee = package.price * settings.PLATFORM_FEE_PERCENT // 100
    order = Order(
        gig_id=gig.id,
        buyer_id=current_user.id,
        seller_id=gig.seller_id,
        package_id=package.id,
        # TODO(Phase 3): orders start as PENDING_PAYMENT and become ACTIVE from a payment webhook.
        status=OrderStatus.PENDING,
        escrow_status=EscrowStatus.HELD,
        amount=package.price,
        currency=package.currency,
        platform_fee=platform_fee,
        seller_amount=package.price - platform_fee,
        requirements=order_data.requirements,
        delivery_deadline=utcnow() + timedelta(days=package.delivery_time_days),
        max_revisions=package.revisions,
    )
    db.add(order)
    await db.flush()  # assigns order.id

    db.add(
        Transaction(
            order_id=order.id,
            user_id=current_user.id,
            amount=package.price,
            currency=package.currency,
            status=EscrowStatus.HELD,
            type="payment",
            description=f"Payment for order #{order.id}",
        )
    )
    notify(
        db,
        user_id=gig.seller_id,
        type="new_order",
        title="New Order Received",
        message=f"You have a new order for '{gig.title}'",
        entity_type="order",
        entity_id=order.id,
        action_url=_order_url(order),
    )
    await db.commit()
    return await _load_order(db, order.id)


@router.get("", response_model=OrderSearchResponse)
async def search_orders(
    filters: Annotated[OrderSearchFilters, Query()], current_user: CurrentUser, db: DbSession
) -> OrderSearchResponse:
    query = select(Order)
    role = filters.role
    if role is None and current_user.role != UserRole.ADMIN:
        role = "seller" if current_user.role == UserRole.SELLER else "buyer"
    if role == "buyer":
        query = query.where(Order.buyer_id == current_user.id)
    elif role == "seller":
        query = query.where(Order.seller_id == current_user.id)
    # role is None only for admins: they see every order.
    if filters.status is not None:
        query = query.where(Order.status == filters.status)

    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.execute(
        query.options(*_order_options())
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset(filters.offset)
        .limit(filters.limit)
    )
    items = [
        OrderListItem(
            id=order.id,
            gig_id=order.gig_id,
            buyer_id=order.buyer_id,
            seller_id=order.seller_id,
            status=order.status,
            escrow_status=order.escrow_status,
            amount=order.amount,
            currency=order.currency,
            delivery_deadline=order.delivery_deadline,
            created_at=order.created_at,
            gig_title=order.gig.title,
            gig_image=order.gig.images[0].url if order.gig.images else None,
            buyer_name=display_name(order.buyer),
            seller_name=display_name(order.seller),
        )
        for order in result.scalars().all()
    ]
    return OrderSearchResponse.build(items, total, filters)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(order_id: int, current_user: CurrentUser, db: DbSession) -> Order:
    order = await _load_order(db, order_id)
    _ensure_party(order, current_user)
    return order


@router.patch("/{order_id}", response_model=OrderResponse)
async def update_order(
    order_id: int, order_data: OrderUpdate, current_user: CurrentUser, db: DbSession
) -> Order:
    # TODO(Phase 2, ROADMAP S2): remove free-form status changes; use explicit transitions.
    order = await _load_order(db, order_id)
    _ensure_party(order, current_user)
    for field, value in order_data.model_dump(exclude_unset=True).items():
        setattr(order, field, value)
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/deliver", response_model=OrderResponse)
async def deliver_order(
    order_id: int, delivery_data: OrderDeliveryRequest, current_user: CurrentUser, db: DbSession
) -> Order:
    order = await _load_order(db, order_id)
    if order.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only seller can deliver order")
    if order.status not in (OrderStatus.ACTIVE, OrderStatus.REVISION):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order cannot be delivered in current status",
        )

    order.status = OrderStatus.DELIVERED
    order.delivered_at = utcnow()
    db.add(
        Message(
            order_id=order.id,
            sender_id=current_user.id,
            receiver_id=order.buyer_id,
            content=delivery_data.delivery_message,
            attachments=delivery_data.attachments,
        )
    )
    notify(
        db,
        user_id=order.buyer_id,
        type="order_delivered",
        title="Order Delivered",
        message=f"Your order for '{order.gig.title}' has been delivered",
        entity_type="order",
        entity_id=order.id,
        action_url=_order_url(order),
    )
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/approve", response_model=OrderResponse)
async def approve_order(order_id: int, current_user: CurrentUser, db: DbSession) -> Order:
    # TODO(Phase 2, ROADMAP M3): lock the row (SELECT ... FOR UPDATE) so two approvals cannot race.
    order = await _load_order(db, order_id)
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only buyer can approve order")
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Order is not in delivered status"
        )

    now = utcnow()
    order.status = OrderStatus.COMPLETED
    order.completed_at = now
    order.escrow_status = EscrowStatus.RELEASED
    db.add(
        Transaction(
            order_id=order.id,
            user_id=order.seller_id,
            amount=order.seller_amount,
            currency=order.currency,
            status=EscrowStatus.RELEASED,
            type="release",
            description=f"Escrow released for order #{order.id}",
            processed_at=now,
        )
    )
    if order.seller.profile is not None:
        order.seller.profile.completed_orders += 1
    notify(
        db,
        user_id=order.seller_id,
        type="order_completed",
        title="Order Completed",
        message=f"Order for '{order.gig.title}' has been completed and payment released",
        entity_type="order",
        entity_id=order.id,
        action_url=_order_url(order),
    )
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/revision", response_model=OrderResponse)
async def request_revision(
    order_id: int, revision_data: OrderRevisionRequest, current_user: CurrentUser, db: DbSession
) -> Order:
    order = await _load_order(db, order_id)
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only buyer can request revision")
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Can only request revision on delivered orders",
        )
    if order.revision_count >= order.max_revisions:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum revisions reached")

    order.status = OrderStatus.REVISION
    order.revision_count += 1
    db.add(
        Message(
            order_id=order.id,
            sender_id=current_user.id,
            receiver_id=order.seller_id,
            content=f"Revision requested: {revision_data.revision_message}",
            attachments=revision_data.attachments,
        )
    )
    notify(
        db,
        user_id=order.seller_id,
        type="revision_requested",
        title="Revision Requested",
        message=f"Buyer requested revision for order '{order.gig.title}'",
        entity_type="order",
        entity_id=order.id,
        action_url=_order_url(order),
    )
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: int,
    cancellation_data: OrderCancellationRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> Order:
    order = await _load_order(db, order_id)
    _ensure_party(order, current_user)
    # TODO(Phase 2, ROADMAP S3): per-state cancellation rules; delivered or disputed orders must
    # not be cancellable unilaterally.
    if order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order cannot be cancelled")

    now = utcnow()
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = now
    order.cancellation_reason = cancellation_data.reason
    if order.escrow_status == EscrowStatus.HELD:
        order.escrow_status = EscrowStatus.REFUNDED
        db.add(
            Transaction(
                order_id=order.id,
                user_id=order.buyer_id,
                amount=order.amount,
                currency=order.currency,
                status=EscrowStatus.REFUNDED,
                type="refund",
                description=f"Refund for cancelled order #{order.id}",
                processed_at=now,
            )
        )

    other_user_id = order.seller_id if order.buyer_id == current_user.id else order.buyer_id
    notify(
        db,
        user_id=other_user_id,
        type="order_cancelled",
        title="Order Cancelled",
        message=f"Order for '{order.gig.title}' has been cancelled",
        entity_type="order",
        entity_id=order.id,
        action_url=_order_url(order),
    )
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/dispute", response_model=OrderResponse)
async def open_dispute(
    order_id: int, dispute_data: OrderDisputeRequest, current_user: CurrentUser, db: DbSession
) -> Order:
    order = await _load_order(db, order_id)
    _ensure_party(order, current_user, allow_admin=False)
    if order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot dispute completed or cancelled order",
        )
    existing = await db.execute(
        select(Dispute.id).where(Dispute.order_id == order_id, Dispute.status.in_(["open", "in_review"]))
    )
    if existing.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Dispute already exists for this order"
        )

    order.status = OrderStatus.DISPUTED
    dispute = Dispute(
        order_id=order.id, initiator_id=current_user.id, reason=dispute_data.reason, status="open"
    )
    db.add(dispute)
    await db.flush()  # assigns dispute.id for the notifications

    admin_ids = await db.execute(select(User.id).where(User.role == UserRole.ADMIN))
    for admin_id in admin_ids.scalars().all():
        notify(
            db,
            user_id=admin_id,
            type="dispute_opened",
            title="New Dispute Opened",
            message=f"Dispute opened for order #{order.id}: {dispute_data.reason[:100]}",
            entity_type="dispute",
            entity_id=dispute.id,
            action_url=f"/admin/disputes/{dispute.id}",
        )
    await db.commit()
    return await _load_order(db, order.id)

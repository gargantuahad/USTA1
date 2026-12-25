from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.api.rate_limit import user_rate_limit
from app.api.v1.endpoints.media import require_own_media
from app.api.v1.serializers import display_name
from app.application import orders as order_service
from app.application import payments as payment_service
from app.application.notifications import notify
from app.application.orders import OrderError, order_load_options
from app.application.payments import CheckoutError
from app.domain.marketplace import EscrowStatus, Gig, GigStatus, Order, OrderStatus
from app.domain.payments import Payment
from app.domain.user import User, UserRole
from app.infrastructure.payments import get_payment_provider
from app.infrastructure.payments.base import PaymentProvider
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
from app.schemas.payment import CheckoutResponse
from app.utils.time import utcnow

router = APIRouter()

Provider = Annotated[PaymentProvider, Depends(get_payment_provider)]

IdempotencyKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=100,
        description="Send the same key when retrying; the same order is returned instead of a new one.",
    ),
]


def _http_error(exc: OrderError) -> HTTPException:
    code = status.HTTP_403_FORBIDDEN if exc.forbidden else status.HTTP_409_CONFLICT
    return HTTPException(status_code=code, detail=exc.detail)


async def _load_order(db: DbSession, order_id: int) -> Order:
    result = await db.execute(
        select(Order)
        .options(*order_load_options())
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


async def _locked(db: DbSession, order_id: int, user: User) -> Order:
    order = await order_service.lock_order(db, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    try:
        order_service.actor_for(order, user)
    except OrderError as exc:
        raise _http_error(exc) from None
    return order


async def _find_by_idempotency_key(db: DbSession, buyer_id: int, key: str) -> Order | None:
    result = await db.execute(
        select(Order.id).where(Order.buyer_id == buyer_id, Order.idempotency_key == key)
    )
    order_id = result.scalar_one_or_none()
    return await _load_order(db, order_id) if order_id is not None else None


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(user_rate_limit("create-order", limit=20, window_seconds=3600))],
)
async def create_order(
    order_data: OrderCreate,
    current_user: CurrentUser,
    db: DbSession,
    response: Response,
    idempotency_key: IdempotencyKey = None,
) -> Order:
    buyer_id = current_user.id  # read now: a rollback below expires current_user
    if idempotency_key is not None:
        existing = await _find_by_idempotency_key(db, buyer_id, idempotency_key)
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return existing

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

    platform_fee = order_service.fee_for(package.price)
    order = Order(
        gig_id=gig.id,
        buyer_id=current_user.id,
        seller_id=gig.seller_id,
        package_id=package.id,
        # Waits for payment: POST /orders/{id}/checkout, then a verified provider webhook.
        status=OrderStatus.PENDING_PAYMENT,
        escrow_status=EscrowStatus.NONE,
        amount=package.price,
        currency=package.currency,
        platform_fee=platform_fee,
        seller_amount=package.price - platform_fee,
        requirements=order_data.requirements,
        delivery_deadline=utcnow() + timedelta(days=package.delivery_time_days),
        max_revisions=package.revisions,
        idempotency_key=idempotency_key,
    )
    db.add(order)
    try:
        await db.flush()  # assigns order.id
    except IntegrityError:
        # A concurrent retry with the same key won the race; return its order.
        await db.rollback()
        if idempotency_key is not None:
            existing = await _find_by_idempotency_key(db, buyer_id, idempotency_key)
            if existing is not None:
                response.status_code = status.HTTP_200_OK
                return existing
        raise

    notify(
        db,
        user_id=gig.seller_id,
        type="new_order",
        title="New Order Received",
        message=f"You have a new order for '{gig.title}'",
        params={"order": order.id, "gig": gig.title},
        entity_type="order",
        entity_id=order.id,
        action_url=f"/orders/{order.id}",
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
        query.options(*order_load_options())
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
    try:
        order_service.actor_for(order, current_user)
    except OrderError as exc:
        raise _http_error(exc) from None
    return order


@router.patch("/{order_id}", response_model=OrderResponse)
async def update_order(
    order_id: int, order_data: OrderUpdate, current_user: CurrentUser, db: DbSession
) -> Order:
    order = await _locked(db, order_id, current_user)
    if order.buyer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the buyer can edit requirements"
        )
    if order.status not in (OrderStatus.PENDING_PAYMENT, OrderStatus.ACTIVE):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Requirements can no longer be changed"
        )
    order.requirements = order_data.requirements
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/checkout", response_model=CheckoutResponse)
async def checkout(order_id: int, current_user: CurrentUser, db: DbSession, provider: Provider) -> Payment:
    """Start (or resume) payment for an order. Returns the provider page to send the buyer to."""
    order = await _locked(db, order_id, current_user)
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the buyer can pay")
    try:
        payment = await payment_service.start_checkout(db, order, provider)
    except CheckoutError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    await db.commit()
    return payment


@router.post("/{order_id}/deliver", response_model=OrderResponse)
async def deliver_order(
    order_id: int, body: OrderDeliveryRequest, current_user: CurrentUser, db: DbSession
) -> Order:
    await require_own_media(db, current_user.id, body.attachments)
    order = await _locked(db, order_id, current_user)
    try:
        order_service.deliver(db, order, current_user, body.delivery_message, body.attachments)
    except OrderError as exc:
        raise _http_error(exc) from None
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/approve", response_model=OrderResponse)
async def approve_order(order_id: int, current_user: CurrentUser, db: DbSession) -> Order:
    order = await _locked(db, order_id, current_user)
    try:
        await order_service.approve(db, order, current_user)
    except OrderError as exc:
        raise _http_error(exc) from None
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/revision", response_model=OrderResponse)
async def request_revision(
    order_id: int, body: OrderRevisionRequest, current_user: CurrentUser, db: DbSession
) -> Order:
    await require_own_media(db, current_user.id, body.attachments)
    order = await _locked(db, order_id, current_user)
    try:
        order_service.request_revision(db, order, current_user, body.revision_message, body.attachments)
    except OrderError as exc:
        raise _http_error(exc) from None
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: int, body: OrderCancellationRequest, current_user: CurrentUser, db: DbSession
) -> Order:
    order = await _locked(db, order_id, current_user)
    try:
        await order_service.cancel(db, order, current_user, body.reason)
    except OrderError as exc:
        raise _http_error(exc) from None
    await db.commit()
    return await _load_order(db, order.id)


@router.post("/{order_id}/dispute", response_model=OrderResponse)
async def open_dispute(
    order_id: int, body: OrderDisputeRequest, current_user: CurrentUser, db: DbSession
) -> Order:
    order = await _locked(db, order_id, current_user)
    try:
        await order_service.open_dispute(db, order, current_user, body.reason)
    except OrderError as exc:
        raise _http_error(exc) from None
    await db.commit()
    return await _load_order(db, order.id)

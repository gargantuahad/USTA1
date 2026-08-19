from typing import Annotated, List, Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.domain.user import User, UserRole, UserStatus, Profile
from app.domain.gig import (
    Gig, GigStatus, GigPackage, Order, OrderStatus, EscrowStatus,
    Review, Message, Transaction, Favorite, Notification, Dispute
)
from app.schemas.order import (
    OrderCreate, OrderUpdate, OrderResponse, OrderListItem,
    OrderSearchFilters, OrderSearchResponse,
    OrderDeliveryRequest, OrderRevisionRequest, OrderCompletionRequest,
    OrderCancellationRequest, OrderDisputeRequest,
)
from app.api.v1.endpoints.auth import get_current_active_user, require_role

router = APIRouter()


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    order_data: OrderCreate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify gig exists and is active
    result = await db.execute(
        select(Gig)
        .options(selectinload(Gig.packages))
        .where(Gig.id == order_data.gig_id, Gig.status == GigStatus.ACTIVE)
    )
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found or not active")
    
    # Verify package exists and belongs to gig
    package = next((p for p in gig.packages if p.id == order_data.package_id and p.is_active), None)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found or not active")
    
    # Check if user is not buying their own gig
    if gig.seller_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot buy your own gig")
    
    # Calculate amounts
    platform_fee = int(package.price * 0.1)  # 10% platform fee
    seller_amount = package.price - platform_fee
    
    # Calculate delivery deadline
    delivery_deadline = datetime.utcnow() + timedelta(days=package.delivery_time_days)
    
    # Create order
    order = Order(
        gig_id=gig.id,
        buyer_id=current_user.id,
        seller_id=gig.seller_id,
        package_id=package.id,
        status=OrderStatus.PENDING,
        escrow_status=EscrowStatus.HELD,
        amount=package.price,
        currency=package.currency,
        platform_fee=platform_fee,
        seller_amount=seller_amount,
        requirements=order_data.requirements,
        delivery_deadline=delivery_deadline,
        max_revisions=package.revisions,
    )
    db.add(order)
    await db.flush()
    
    # Create escrow transaction
    transaction = Transaction(
        order_id=order.id,
        user_id=current_user.id,
        amount=package.price,
        currency=package.currency,
        status=EscrowStatus.HELD,
        type="payment",
        description=f"Payment for order #{order.id}",
    )
    db.add(transaction)
    
    # Create notification for seller
    notification = Notification(
        user_id=gig.seller_id,
        type="new_order",
        title="New Order Received",
        message=f"You have a new order for '{gig.title}'",
        related_entity_type="order",
        related_entity_id=order.id,
        action_url=f"/orders/{order.id}",
    )
    db.add(notification)
    
    await db.commit()
    await db.refresh(order)
    
    # Load relationships for response
    result = await db.execute(
        select(Order)
        .options(
            selectinload(Order.gig),
            selectinload(Order.package),
            selectinload(Order.buyer).selectinload(User.profile),
            selectinload(Order.seller).selectinload(User.profile),
        )
        .where(Order.id == order.id)
    )
    order = result.scalar_one()
    
    return OrderResponse.model_validate(order)


@router.get("", response_model=OrderSearchResponse)
async def search_orders(
    filters: Annotated[OrderSearchFilters, Query()],
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    query = select(Order)
    
    # Filter by role
    if filters.role == "buyer" or (filters.role is None and current_user.role == UserRole.BUYER):
        query = query.where(Order.buyer_id == current_user.id)
    elif filters.role == "seller" or (filters.role is None and current_user.role == UserRole.SELLER):
        query = query.where(Order.seller_id == current_user.id)
    elif current_user.role == UserRole.ADMIN:
        pass  # Admin sees all
    else:
        raise HTTPException(status_code=403, detail="Invalid role filter")
    
    if filters.status:
        query = query.where(Order.status == filters.status)
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # Paginate
    offset = (filters.page - 1) * filters.limit
    query = query.order_by(Order.created_at.desc()).offset(offset).limit(filters.limit)
    
    # Load relationships
    query = query.options(
        selectinload(Order.gig),
        selectinload(Order.package),
        selectinload(Order.buyer).selectinload(User.profile),
        selectinload(Order.seller).selectinload(User.profile),
    )
    
    result = await db.execute(query)
    orders = result.scalars().all()
    
    items = []
    for order in orders:
        items.append(OrderListItem(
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
            gig_image=order.gig.gallery_images[0] if order.gig.gallery_images else None,
            buyer_name=order.buyer.profile.full_name if order.buyer.profile else order.buyer.email,
            seller_name=order.seller.profile.full_name if order.seller.profile else order.seller.email,
        ))
    
    return OrderSearchResponse(
        items=items,
        total=total,
        page=filters.page,
        limit=filters.limit,
        total_pages=(total + filters.limit - 1) // filters.limit,
    )


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Order)
        .options(
            selectinload(Order.gig),
            selectinload(Order.package),
            selectinload(Order.buyer).selectinload(User.profile),
            selectinload(Order.seller).selectinload(User.profile),
            selectinload(Order.reviews),
            selectinload(Order.messages),
            selectinload(Order.transactions),
        )
        .where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check authorization
    if order.buyer_id != current_user.id and order.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized to view this order")
    
    return OrderResponse.model_validate(order)


@router.patch("/{order_id}", response_model=OrderResponse)
async def update_order(
    order_id: int,
    order_data: OrderUpdate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check authorization
    if order.buyer_id != current_user.id and order.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    update_data = order_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(order, field, value)
    
    await db.commit()
    await db.refresh(order)
    
    return OrderResponse.model_validate(order)


@router.post("/{order_id}/deliver", response_model=OrderResponse)
async def deliver_order(
    order_id: int,
    delivery_data: OrderDeliveryRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.seller_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only seller can deliver order")
    
    if order.status not in [OrderStatus.ACTIVE, OrderStatus.REVISION]:
        raise HTTPException(status_code=400, detail="Order cannot be delivered in current status")
    
    order.status = OrderStatus.DELIVERED
    order.delivered_at = datetime.utcnow()
    
    # Create delivery message
    message = Message(
        order_id=order.id,
        sender_id=current_user.id,
        receiver_id=order.buyer_id,
        content=delivery_data.delivery_message,
        attachments=delivery_data.attachments,
    )
    db.add(message)
    
    # Notify buyer
    notification = Notification(
        user_id=order.buyer_id,
        type="order_delivered",
        title="Order Delivered",
        message=f"Your order for '{order.gig.title}' has been delivered",
        related_entity_type="order",
        related_entity_id=order.id,
        action_url=f"/orders/{order.id}",
    )
    db.add(notification)
    
    await db.commit()
    await db.refresh(order)
    
    return OrderResponse.model_validate(order)


@router.post("/{order_id}/approve", response_model=OrderResponse)
async def approve_order(
    order_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only buyer can approve order")
    
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(status_code=400, detail="Order is not in delivered status")
    
    order.status = OrderStatus.COMPLETED
    order.completed_at = datetime.utcnow()
    order.escrow_status = EscrowStatus.RELEASED
    
    # Release escrow to seller
    transaction = Transaction(
        order_id=order.id,
        user_id=order.seller_id,
        amount=order.seller_amount,
        currency=order.currency,
        status=EscrowStatus.RELEASED,
        type="release",
        description=f"Escrow released for order #{order.id}",
        processed_at=datetime.utcnow(),
    )
    db.add(transaction)
    
    # Update seller stats
    seller_profile_result = await db.execute(select(Profile).where(Profile.user_id == order.seller_id))
    seller_profile = seller_profile_result.scalar_one_or_none()
    if seller_profile:
        seller_profile.completed_orders += 1
    
    # Notify seller
    notification = Notification(
        user_id=order.seller_id,
        type="order_completed",
        title="Order Completed",
        message=f"Order for '{order.gig.title}' has been completed and payment released",
        related_entity_type="order",
        related_entity_id=order.id,
        action_url=f"/orders/{order.id}",
    )
    db.add(notification)
    
    await db.commit()
    await db.refresh(order)
    
    return OrderResponse.model_validate(order)


@router.post("/{order_id}/revision", response_model=OrderResponse)
async def request_revision(
    order_id: int,
    revision_data: OrderRevisionRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only buyer can request revision")
    
    if order.status != OrderStatus.DELIVERED:
        raise HTTPException(status_code=400, detail="Can only request revision on delivered orders")
    
    if order.revision_count >= order.max_revisions:
        raise HTTPException(status_code=400, detail="Maximum revisions reached")
    
    order.status = OrderStatus.REVISION
    order.revision_count += 1
    
    # Create revision message
    message = Message(
        order_id=order.id,
        sender_id=current_user.id,
        receiver_id=order.seller_id,
        content=f"Revision requested: {revision_data.revision_message}",
        attachments=revision_data.attachments,
    )
    db.add(message)
    
    # Notify seller
    notification = Notification(
        user_id=order.seller_id,
        type="revision_requested",
        title="Revision Requested",
        message=f"Buyer requested revision for order '{order.gig.title}'",
        related_entity_type="order",
        related_entity_id=order.id,
        action_url=f"/orders/{order.id}",
    )
    db.add(notification)
    
    await db.commit()
    await db.refresh(order)
    
    return OrderResponse.model_validate(order)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: int,
    cancellation_data: OrderCancellationRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.buyer_id != current_user.id and order.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    if order.status in [OrderStatus.COMPLETED, OrderStatus.CANCELLED]:
        raise HTTPException(status_code=400, detail="Order cannot be cancelled")
    
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = datetime.utcnow()
    order.cancellation_reason = cancellation_data.reason
    
    # Refund escrow if held
    if order.escrow_status == EscrowStatus.HELD:
        order.escrow_status = EscrowStatus.REFUNDED
        
        transaction = Transaction(
            order_id=order.id,
            user_id=order.buyer_id,
            amount=order.amount,
            currency=order.currency,
            status=EscrowStatus.REFUNDED,
            type="refund",
            description=f"Refund for cancelled order #{order.id}",
            processed_at=datetime.utcnow(),
        )
        db.add(transaction)
    
    # Notify other party
    other_user_id = order.seller_id if order.buyer_id == current_user.id else order.buyer_id
    notification = Notification(
        user_id=other_user_id,
        type="order_cancelled",
        title="Order Cancelled",
        message=f"Order for '{order.gig.title}' has been cancelled",
        related_entity_type="order",
        related_entity_id=order.id,
        action_url=f"/orders/{order.id}",
    )
    db.add(notification)
    
    await db.commit()
    await db.refresh(order)
    
    return OrderResponse.model_validate(order)


@router.post("/{order_id}/dispute", response_model=OrderResponse)
async def open_dispute(
    order_id: int,
    dispute_data: OrderDisputeRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.buyer_id != current_user.id and order.seller_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    if order.status in [OrderStatus.COMPLETED, OrderStatus.CANCELLED]:
        raise HTTPException(status_code=400, detail="Cannot dispute completed or cancelled order")
    
    # Check if dispute already exists
    existing_dispute = await db.execute(
        select(Dispute).where(Dispute.order_id == order_id, Dispute.status.in_(["open", "in_review"]))
    )
    if existing_dispute.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Dispute already exists for this order")
    
    order.status = OrderStatus.DISPUTED
    
    dispute = Dispute(
        order_id=order.id,
        initiator_id=current_user.id,
        reason=dispute_data.reason,
        status="open",
    )
    db.add(dispute)
    
    # Notify admin
    admin_result = await db.execute(select(User).where(User.role == UserRole.ADMIN))
    admins = admin_result.scalars().all()
    for admin in admins:
        notification = Notification(
            user_id=admin.id,
            type="dispute_opened",
            title="New Dispute Opened",
            message=f"Dispute opened for order #{order.id}: {dispute_data.reason[:100]}",
            related_entity_type="dispute",
            related_entity_id=dispute.id,
            action_url=f"/admin/disputes/{dispute.id}",
        )
        db.add(notification)
    
    await db.commit()
    await db.refresh(order)
    
    return OrderResponse.model_validate(order)
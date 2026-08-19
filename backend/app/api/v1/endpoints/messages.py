from typing import Annotated, List
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.domain.user import User, UserRole
from app.domain.gig import Message, Order, OrderStatus
from app.schemas.message import MessageCreate, MessageResponse, MessageListItem, MessageSearchFilters, MessageSearchResponse
from app.api.v1.endpoints.auth import get_current_active_user

router = APIRouter()


@router.post("", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    message_data: MessageCreate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify order exists
    result = await db.execute(
        select(Order).where(Order.id == message_data.order_id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check if user is part of the order
    if order.buyer_id != current_user.id and order.seller_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to message in this order")
    
    # Verify receiver is the other party
    expected_receiver = order.seller_id if order.buyer_id == current_user.id else order.buyer_id
    if message_data.receiver_id != expected_receiver:
        raise HTTPException(status_code=400, detail="Invalid receiver")
    
    # Create message
    message = Message(
        order_id=message_data.order_id,
        sender_id=current_user.id,
        receiver_id=message_data.receiver_id,
        content=message_data.content,
        attachments=message_data.attachments,
    )
    db.add(message)
    
    # Create notification for receiver
    notification = Notification(
        user_id=message_data.receiver_id,
        type="new_message",
        title="New Message",
        message=f"New message from {current_user.profile.full_name if current_user.profile else current_user.email}",
        related_entity_type="message",
        related_entity_id=message.id,
        action_url=f"/orders/{order.id}#messages",
    )
    db.add(notification)
    
    await db.commit()
    await db.refresh(message)
    
    # Load sender for response
    result = await db.execute(
        select(Message)
        .options(selectinload(Message.sender).selectinload(User.profile))
        .where(Message.id == message.id)
    )
    message = result.scalar_one()
    
    return MessageResponse.model_validate(message)


@router.get("", response_model=MessageSearchResponse)
async def get_messages(
    filters: Annotated[MessageSearchFilters, Query()],
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    query = select(Message).where(
        or_(Message.sender_id == current_user.id, Message.receiver_id == current_user.id)
    )
    
    if filters.order_id:
        query = query.where(Message.order_id == filters.order_id)
    
    if filters.is_read is not None:
        query = query.where(Message.is_read == filters.is_read)
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # Count unread
    unread_query = select(func.count()).where(
        Message.receiver_id == current_user.id,
        Message.is_read == False
    )
    unread_result = await db.execute(unread_query)
    unread_count = unread_result.scalar()
    
    # Paginate
    offset = (filters.page - 1) * filters.limit
    query = query.order_by(Message.created_at.desc()).offset(offset).limit(filters.limit)
    
    # Load relationships
    query = query.options(
        selectinload(Message.sender).selectinload(User.profile),
        selectinload(Message.order).selectinload(Order.gig),
    )
    
    result = await db.execute(query)
    messages = result.scalars().all()
    
    items = []
    for msg in messages:
        items.append(MessageListItem(
            id=msg.id,
            order_id=msg.order_id,
            sender_id=msg.sender_id,
            content=msg.content,
            is_read=msg.is_read,
            created_at=msg.created_at,
            sender_name=msg.sender.profile.full_name if msg.sender.profile else msg.sender.email,
            sender_avatar=msg.sender.profile.avatar_url if msg.sender.profile else None,
        ))
    
    return MessageSearchResponse(
        items=items,
        total=total,
        page=filters.page,
        limit=filters.limit,
        total_pages=(total + filters.limit - 1) // filters.limit,
        unread_count=unread_count,
    )


@router.get("/order/{order_id}", response_model=List[MessageResponse])
async def get_order_messages(
    order_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify order exists and user is part of it
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.buyer_id != current_user.id and order.seller_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    result = await db.execute(
        select(Message)
        .options(
            selectinload(Message.sender).selectinload(User.profile),
            selectinload(Message.receiver).selectinload(User.profile),
        )
        .where(Message.order_id == order_id)
        .order_by(Message.created_at.asc())
    )
    messages = result.scalars().all()
    
    return [MessageResponse.model_validate(m) for m in messages]


@router.patch("/{message_id}/read", response_model=MessageResponse)
async def mark_message_read(
    message_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    if message.receiver_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    if not message.is_read:
        message.is_read = True
        message.read_at = datetime.utcnow()
        await db.commit()
        await db.refresh(message)
    
    return MessageResponse.model_validate(message)


@router.post("/order/{order_id}/read-all")
async def mark_all_order_messages_read(
    order_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify order exists and user is part of it
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.buyer_id != current_user.id and order.seller_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Mark all unread messages in this order as read
    result = await db.execute(
        select(Message).where(
            Message.order_id == order_id,
            Message.receiver_id == current_user.id,
            Message.is_read == False
        )
    )
    messages = result.scalars().all()
    
    for msg in messages:
        msg.is_read = True
        msg.read_at = datetime.utcnow()
    
    await db.commit()
    
    return {"marked_read": len(messages)}
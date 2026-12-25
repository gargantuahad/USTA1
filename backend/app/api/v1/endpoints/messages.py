from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import CursorResult, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.api.rate_limit import user_rate_limit
from app.api.v1.endpoints.media import require_own_media
from app.api.v1.serializers import display_name
from app.application.notifications import notify
from app.application.orders import order_message
from app.domain.marketplace import Message, Order
from app.domain.user import User
from app.schemas.message import (
    MessageCreate,
    MessageListItem,
    MessageResponse,
    MessageSearchFilters,
    MessageSearchResponse,
)
from app.utils.time import utcnow

router = APIRouter()


async def _get_order_as_party(db: AsyncSession, order_id: int, user: User) -> Order:
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if user.id not in (order.buyer_id, order.seller_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")
    return order


@router.post(
    "",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(user_rate_limit("send-message", limit=30, window_seconds=60))],
)
async def send_message(message_data: MessageCreate, current_user: CurrentUser, db: DbSession) -> Message:
    order = await _get_order_as_party(db, message_data.order_id, current_user)
    expected_receiver = order.seller_id if order.buyer_id == current_user.id else order.buyer_id
    if message_data.receiver_id != expected_receiver:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid receiver")
    await require_own_media(db, current_user.id, message_data.attachments)

    message = order_message(order, current_user.id, message_data.content, message_data.attachments)
    db.add(message)
    await db.flush()  # assigns message.id
    notify(
        db,
        user_id=expected_receiver,
        type="new_message",
        title="New Message",
        message=f"New message from {display_name(current_user)}",
        params={"name": display_name(current_user), "order": order.id},
        entity_type="message",
        entity_id=message.id,
        action_url=f"/orders/{order.id}#messages",
    )
    await db.commit()
    return message


@router.get("", response_model=MessageSearchResponse)
async def get_messages(
    filters: Annotated[MessageSearchFilters, Query()], current_user: CurrentUser, db: DbSession
) -> MessageSearchResponse:
    query = select(Message).where(
        or_(Message.sender_id == current_user.id, Message.receiver_id == current_user.id)
    )
    if filters.order_id is not None:
        query = query.where(Message.order_id == filters.order_id)
    if filters.is_read is not None:
        query = query.where(Message.is_read.is_(filters.is_read))

    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    unread_count = (
        await db.execute(
            select(func.count(Message.id)).where(
                Message.receiver_id == current_user.id, Message.is_read.is_(False)
            )
        )
    ).scalar_one()

    result = await db.execute(
        query.options(selectinload(Message.sender).selectinload(User.profile))
        .order_by(Message.created_at.desc(), Message.id.desc())
        .offset(filters.offset)
        .limit(filters.limit)
    )
    items = [
        MessageListItem(
            id=msg.id,
            order_id=msg.order_id,
            sender_id=msg.sender_id,
            receiver_id=msg.receiver_id,
            content=msg.content,
            is_read=msg.is_read,
            created_at=msg.created_at,
            sender_name=display_name(msg.sender),
            sender_avatar=msg.sender.profile.avatar_url if msg.sender.profile else None,
        )
        for msg in result.scalars().all()
    ]
    return MessageSearchResponse.build(items, total, filters, unread_count=unread_count)


@router.get("/order/{order_id}", response_model=list[MessageResponse])
async def get_order_messages(order_id: int, current_user: CurrentUser, db: DbSession) -> list[Message]:
    # TODO(Phase 2): paginate long conversations.
    await _get_order_as_party(db, order_id, current_user)
    result = await db.execute(
        select(Message)
        .where(Message.order_id == order_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    )
    return list(result.scalars().all())


@router.patch("/{message_id}/read", response_model=MessageResponse)
async def mark_message_read(message_id: int, current_user: CurrentUser, db: DbSession) -> Message:
    message = await db.get(Message, message_id)
    if message is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    if message.receiver_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")
    if not message.is_read:
        message.is_read = True
        message.read_at = utcnow()
        await db.commit()
    return message


@router.post("/order/{order_id}/read-all")
async def mark_all_order_messages_read(
    order_id: int, current_user: CurrentUser, db: DbSession
) -> dict[str, int]:
    await _get_order_as_party(db, order_id, current_user)
    result = await db.execute(
        update(Message)
        .where(
            Message.order_id == order_id,
            Message.receiver_id == current_user.id,
            Message.is_read.is_(False),
        )
        .values(is_read=True, read_at=utcnow())
    )
    await db.commit()
    return {"marked_read": cast(CursorResult[Any], result).rowcount}

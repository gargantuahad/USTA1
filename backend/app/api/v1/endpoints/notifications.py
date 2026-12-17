from typing import Annotated, Any, cast

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import CursorResult, func, select, update

from app.api.deps import CurrentUser, DbSession
from app.domain.marketplace import Notification
from app.schemas.notification import MarkedRead, NotificationFilters, NotificationPage, NotificationResponse
from app.utils.time import utcnow

router = APIRouter()


@router.get("", response_model=NotificationPage)
async def list_notifications(
    current_user: CurrentUser, db: DbSession, filters: Annotated[NotificationFilters, Query()]
) -> NotificationPage:
    mine = select(Notification).where(Notification.user_id == current_user.id)
    query = mine.where(Notification.is_read.is_(False)) if filters.unread_only else mine
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    unread = (
        await db.execute(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        )
    ).scalar_one()
    result = await db.execute(
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset(filters.offset)
        .limit(filters.limit)
    )
    items = [NotificationResponse.model_validate(n) for n in result.scalars().all()]
    return NotificationPage.build(items, total, filters, unread_count=unread)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
async def mark_read(notification_id: int, current_user: CurrentUser, db: DbSession) -> Notification:
    notification = await db.get(Notification, notification_id)
    # 404 rather than 403 for other people's notifications: do not confirm they exist.
    if notification is None or notification.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = utcnow()
        await db.commit()
        await db.refresh(notification)
    return notification


@router.post("/read-all", response_model=MarkedRead)
async def mark_all_read(current_user: CurrentUser, db: DbSession) -> MarkedRead:
    result = await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=utcnow())
    )
    await db.commit()
    return MarkedRead(marked_read=cast(CursorResult[Any], result).rowcount)

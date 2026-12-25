"""Reporting a gig, a user or a message to the admins."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.api.rate_limit import user_rate_limit
from app.api.v1.serializers import display_name
from app.application.notifications import notify
from app.domain.marketplace import Gig, GigStatus, Message
from app.domain.operations import Report, ReportTarget
from app.domain.user import User, UserRole
from app.schemas.operations import ReportCreate, ReportCreated

router = APIRouter()


async def _target(db: DbSession, body: ReportCreate, reporter: User) -> Report:
    """The report with its subject and excerpt, or 404 if the reporter cannot see the target."""
    not_found = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nothing to report was found")
    report = Report(
        reporter_id=reporter.id,
        target_type=body.target_type,
        target_id=body.target_id,
        reason=body.reason,
        comment=body.comment,
    )
    if body.target_type == ReportTarget.GIG:
        gig = await db.get(Gig, body.target_id)
        if gig is None or gig.status != GigStatus.ACTIVE:
            raise not_found
        report.subject_id, report.excerpt = gig.seller_id, gig.title
    elif body.target_type == ReportTarget.MESSAGE:
        message = await db.get(Message, body.target_id)
        if message is None or message.receiver_id != reporter.id:
            raise not_found
        report.subject_id, report.excerpt = message.sender_id, message.content[:2000]
        report.order_id = message.order_id
    else:
        user = await db.scalar(
            select(User).options(selectinload(User.profile)).where(User.id == body.target_id)
        )
        if user is None or user.role == UserRole.ADMIN:
            raise not_found
        report.subject_id, report.excerpt = user.id, display_name(user)
    if report.subject_id == reporter.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot report yourself")
    return report


@router.post(
    "",
    response_model=ReportCreated,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(user_rate_limit("report", limit=10, window_seconds=3600))],
)
async def create_report(body: ReportCreate, current_user: CurrentUser, db: DbSession) -> Report:
    report = await _target(db, body, current_user)
    db.add(report)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="You have already reported this"
        ) from None
    admins = await db.scalars(select(User.id).where(User.role == UserRole.ADMIN))
    for admin_id in admins:
        notify(
            db,
            user_id=admin_id,
            type="report_to_review",
            title="New Report",
            message=f"A {report.target_type} was reported: {report.reason}",
            params={"reason": report.reason.value},
            entity_type="report",
            entity_id=report.id,
            action_url="/admin/reports",
        )
    await db.commit()
    return report

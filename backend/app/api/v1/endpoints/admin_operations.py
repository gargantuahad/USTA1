"""Running the platform: the overview, user reports, the audit log, recorded errors and every
category. Every route requires the admin role."""

from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import selectinload

from app.api.deps import AdminUser, DbSession
from app.api.v1.serializers import display_name
from app.application import audit
from app.core.config import settings
from app.domain.marketplace import Category, Dispute, DisputeStatus, Gig, GigStatus, Order, OrderStatus
from app.domain.operations import AdminAction, ErrorEvent, JobRun, Report, ReportStatus
from app.domain.payments import PaymentEvent, Payout, PayoutStatus, Refund, RefundStatus
from app.domain.user import User, UserRole
from app.schemas.common import PageParams
from app.schemas.gig import CategoryResponse
from app.schemas.operations import (
    AuditEntry,
    AuditPage,
    ErrorPage,
    ErrorResponse,
    JobStatus,
    Overview,
    ReportFilters,
    ReportPage,
    ReportResolution,
    ReportResponse,
)
from app.utils.time import utcnow
from app.worker import JOBS

router = APIRouter()


@router.get("/overview", response_model=Overview)
async def overview(_: AdminUser, db: DbSession) -> Overview:
    now = utcnow()
    week_ago = now - timedelta(days=7)

    async def count(model: Any, *where: ColumnElement[bool]) -> int:
        return int(await db.scalar(select(func.count()).select_from(model).where(*where)) or 0)

    users = {
        role: total for role, total in await db.execute(select(User.role, func.count()).group_by(User.role))
    }
    orders = {
        state.value: total
        for state, total in await db.execute(select(Order.status, func.count()).group_by(Order.status))
    }
    completed = (
        await db.execute(
            select(
                func.coalesce(func.sum(Order.platform_fee + Order.seller_amount), 0),
                func.coalesce(func.sum(Order.platform_fee), 0),
            ).where(Order.status == OrderStatus.COMPLETED)
        )
    ).one()
    runs = {run.name: run for run in await db.scalars(select(JobRun))}
    return Overview(
        release=settings.RELEASE,
        currency=settings.CURRENCY,
        buyers=users.get(UserRole.BUYER, 0),
        sellers=users.get(UserRole.SELLER, 0),
        new_users_7d=await count(User, User.created_at >= week_ago),
        published_gigs=await count(Gig, Gig.status == GigStatus.ACTIVE),
        orders_by_status=orders,
        orders_7d=await count(Order, Order.created_at >= week_ago),
        completed_amount=int(completed[0]),
        platform_revenue=int(completed[1]),
        gigs_to_review=await count(Gig, Gig.status == GigStatus.PENDING_REVIEW),
        open_disputes=await count(Dispute, Dispute.status == DisputeStatus.OPEN),
        open_reports=await count(Report, Report.status == ReportStatus.OPEN),
        failed_refunds=await count(Refund, Refund.status == RefundStatus.FAILED),
        failed_payouts=await count(Payout, Payout.status == PayoutStatus.FAILED),
        refunds_waiting=await count(Refund, Refund.status == RefundStatus.PENDING),
        payouts_waiting=await count(Payout, Payout.status == PayoutStatus.PENDING),
        failed_payment_events_7d=await count(
            PaymentEvent, PaymentEvent.error.is_not(None), PaymentEvent.created_at >= week_ago
        ),
        errors_24h=await count(ErrorEvent, ErrorEvent.last_seen_at >= now - timedelta(days=1)),
        jobs=[_job_status(name, every, runs.get(name)) for name, (_, every) in JOBS.items()],
    )


def _job_status(name: str, every: int, run: JobRun | None) -> JobStatus:
    # Without a worker process, jobs wait for a visitor or the daily call: allow for a quiet day.
    patience = timedelta(seconds=every * 3) + timedelta(hours=26 if settings.JOBS_ON_TRAFFIC_SECONDS else 0)
    return JobStatus(
        name=name,
        every_seconds=every,
        started_at=run.started_at if run else None,
        ok=run.ok if run else None,
        result=run.result if run else None,
        error=run.error if run else None,
        late=run is None or run.started_at < utcnow() - patience,
    )


# --- Reports -----------------------------------------------------------------------------


def _report_response(report: Report) -> ReportResponse:
    return ReportResponse(
        **{
            field: getattr(report, field)
            for field in ReportResponse.model_fields
            if field not in ("reporter_name", "subject_name")
        },
        reporter_name=display_name(report.reporter),
        subject_name=display_name(report.subject),
    )


_REPORT_OPTIONS = (
    selectinload(Report.reporter).selectinload(User.profile),
    selectinload(Report.subject).selectinload(User.profile),
)


@router.get("/reports", response_model=ReportPage)
async def list_reports(_: AdminUser, db: DbSession, filters: Annotated[ReportFilters, Query()]) -> ReportPage:
    query = select(Report)
    if filters.status is not None:
        query = query.where(Report.status == filters.status)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.scalars(
        query.options(*_REPORT_OPTIONS)
        .order_by(Report.created_at.asc(), Report.id)
        .offset(filters.offset)
        .limit(filters.limit)
    )
    return ReportPage.build([_report_response(r) for r in result], total, filters)


@router.post("/reports/{report_id}/resolve", response_model=ReportResponse)
async def resolve_report(
    report_id: int, body: ReportResolution, admin: AdminUser, db: DbSession
) -> ReportResponse:
    """Close a report. Acting on it (rejecting the gig, suspending the user) is a separate step."""
    report = await db.scalar(
        select(Report).options(*_REPORT_OPTIONS).where(Report.id == report_id).with_for_update(of=Report)
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if report.status != ReportStatus.OPEN:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Report is already closed")
    report.status = body.status
    report.resolution = body.resolution
    report.resolved_by = admin.id
    report.resolved_at = utcnow()
    audit.record(
        db, admin, f"report.{body.status}", report.target_type, report.target_id, note=body.resolution
    )
    await db.commit()
    return _report_response(report)


# --- Audit log, errors, categories --------------------------------------------------------


@router.get("/audit", response_model=AuditPage)
async def audit_log(_: AdminUser, db: DbSession, params: Annotated[PageParams, Query()]) -> AuditPage:
    total = (await db.execute(select(func.count()).select_from(AdminAction))).scalar_one()
    result = await db.scalars(
        select(AdminAction)
        .options(selectinload(AdminAction.admin).selectinload(User.profile))
        .order_by(AdminAction.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    )
    items = [
        AuditEntry(
            id=entry.id,
            admin_name=display_name(entry.admin),
            action=entry.action,
            target_type=entry.target_type,
            target_id=entry.target_id,
            details=entry.details,
            created_at=entry.created_at,
        )
        for entry in result
    ]
    return AuditPage.build(items, total, params)


@router.get("/errors", response_model=ErrorPage)
async def list_errors(_: AdminUser, db: DbSession, params: Annotated[PageParams, Query()]) -> ErrorPage:
    total = (await db.execute(select(func.count()).select_from(ErrorEvent))).scalar_one()
    result = await db.scalars(
        select(ErrorEvent)
        .order_by(ErrorEvent.last_seen_at.desc(), ErrorEvent.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    )
    return ErrorPage.build([ErrorResponse.model_validate(e) for e in result], total, params)


@router.delete("/errors/{error_id}", status_code=status.HTTP_204_NO_CONTENT)
async def dismiss_error(error_id: int, _: AdminUser, db: DbSession) -> None:
    """Take a fixed error off the list. It comes back if it happens again."""
    error = await db.get(ErrorEvent, error_id)
    if error is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Error not found")
    await db.delete(error)
    await db.commit()


@router.get("/categories", response_model=list[CategoryResponse])
async def all_categories(_: AdminUser, db: DbSession) -> list[Category]:
    """Every category, the hidden ones included."""
    return list(await db.scalars(select(Category).order_by(Category.sort_order, Category.name)))

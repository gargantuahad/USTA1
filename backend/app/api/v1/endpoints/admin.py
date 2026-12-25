"""Moderation and support tools. Every route requires the admin role."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import AdminUser, DbSession
from app.api.v1.endpoints.gigs import load_gig_detail
from app.api.v1.serializers import gig_list_item, gig_list_options
from app.application import audit, ledger
from app.application import orders as order_service
from app.application.auth_tokens import revoke_all_refresh_tokens
from app.application.notifications import notify
from app.application.orders import OrderError, order_load_options
from app.core.config import settings
from app.domain.marketplace import Dispute, Gig, GigStatus
from app.domain.payments import Refund, RefundStatus
from app.domain.user import Profile, User, UserRole, UserStatus
from app.schemas.admin import (
    AdminUserPage,
    DisputeFilters,
    DisputePage,
    DisputeResolution,
    DisputeResponse,
    GigModerationFilters,
    SuspendRequest,
    UserFilters,
)
from app.schemas.gig import GigListPage, GigRejection, GigResponse
from app.schemas.payment import ReconciliationResponse, RefundFilters, RefundPage, RefundResponse
from app.schemas.user import UserWithProfile

router = APIRouter()


# --- Gig moderation ----------------------------------------------------------------------


async def _moderated_gig(db: DbSession, gig_id: int) -> Gig:
    gig = await db.get(Gig, gig_id)
    if gig is None or gig.status == GigStatus.DELETED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    return gig


async def _gig_detail(db: DbSession, gig_id: int) -> Gig:
    return await load_gig_detail(db, gig_id)


@router.get("/gigs/moderation", response_model=GigListPage)
async def moderation_queue(
    _: AdminUser, db: DbSession, params: Annotated[GigModerationFilters, Query()]
) -> GigListPage:
    query = select(Gig).where(Gig.status == GigStatus.PENDING_REVIEW)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    order = Gig.updated_at.asc() if params.sort == "oldest" else Gig.updated_at.desc()
    result = await db.execute(
        query.options(*gig_list_options()).order_by(order, Gig.id).offset(params.offset).limit(params.limit)
    )
    return GigListPage.build([gig_list_item(g) for g in result.scalars().all()], total, params)


@router.post("/gigs/{gig_id}/approve", response_model=GigResponse)
async def approve_gig(gig_id: int, admin: AdminUser, db: DbSession) -> Gig:
    gig = await _moderated_gig(db, gig_id)
    if gig.status != GigStatus.PENDING_REVIEW:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Gig is {gig.status}")
    gig.status = GigStatus.ACTIVE
    gig.rejection_reason = None
    notify(
        db,
        user_id=gig.seller_id,
        type="gig_approved",
        title="Gig Published",
        message=f"Your gig '{gig.title}' is now live",
        params={"gig": gig.title},
        entity_type="gig",
        entity_id=gig.id,
        action_url=f"/gigs/{gig.id}",
    )
    audit.record(db, admin, "gig.approve", "gig", gig.id, title=gig.title)
    await db.commit()
    return await _gig_detail(db, gig.id)


@router.post("/gigs/{gig_id}/reject", response_model=GigResponse)
async def reject_gig(gig_id: int, body: GigRejection, admin: AdminUser, db: DbSession) -> Gig:
    """Reject a gig waiting for review, or take down a published one."""
    gig = await _moderated_gig(db, gig_id)
    if gig.status not in (GigStatus.PENDING_REVIEW, GigStatus.ACTIVE, GigStatus.PAUSED):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Gig is {gig.status}")
    gig.status = GigStatus.REJECTED
    gig.rejection_reason = body.reason
    notify(
        db,
        user_id=gig.seller_id,
        type="gig_rejected",
        title="Gig Needs Changes",
        message=f"Your gig '{gig.title}' was not approved: {body.reason[:200]}",
        params={"gig": gig.title, "reason": body.reason[:200]},
        entity_type="gig",
        entity_id=gig.id,
        action_url=f"/seller/gigs/{gig.id}/edit",
    )
    audit.record(db, admin, "gig.reject", "gig", gig.id, title=gig.title, reason=body.reason)
    await db.commit()
    return await _gig_detail(db, gig.id)


# --- Disputes ----------------------------------------------------------------------------


async def _load_dispute(db: DbSession, dispute_id: int) -> Dispute:
    result = await db.execute(
        select(Dispute)
        .options(selectinload(Dispute.order).options(*order_load_options()))
        .where(Dispute.id == dispute_id)
        .execution_options(populate_existing=True)
    )
    dispute = result.scalar_one_or_none()
    if dispute is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispute not found")
    return dispute


@router.get("/disputes", response_model=DisputePage)
async def list_disputes(
    _: AdminUser, db: DbSession, filters: Annotated[DisputeFilters, Query()]
) -> DisputePage:
    query = select(Dispute)
    if filters.status is not None:
        query = query.where(Dispute.status == filters.status)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.execute(
        query.options(selectinload(Dispute.order).options(*order_load_options()))
        .order_by(Dispute.created_at.asc(), Dispute.id)
        .offset(filters.offset)
        .limit(filters.limit)
    )
    items = [DisputeResponse.model_validate(d) for d in result.scalars().all()]
    return DisputePage.build(items, total, filters)


@router.get("/disputes/{dispute_id}", response_model=DisputeResponse)
async def get_dispute(dispute_id: int, _: AdminUser, db: DbSession) -> Dispute:
    return await _load_dispute(db, dispute_id)


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeResponse)
async def resolve_dispute(
    dispute_id: int, body: DisputeResolution, admin: AdminUser, db: DbSession
) -> Dispute:
    dispute = await db.get(Dispute, dispute_id)
    if dispute is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispute not found")
    order = await order_service.lock_order(db, dispute.order_id)
    assert order is not None  # FK
    await db.refresh(dispute, with_for_update=True)
    try:
        await order_service.resolve_dispute(
            db, order, dispute, admin, body.outcome, body.resolution, body.refund_amount
        )
    except OrderError as exc:
        code = status.HTTP_403_FORBIDDEN if exc.forbidden else status.HTTP_409_CONFLICT
        raise HTTPException(status_code=code, detail=exc.detail) from None
    audit.record(
        db,
        admin,
        "dispute.resolve",
        "order",
        order.id,
        outcome=body.outcome.value,
        refund_amount=dispute.refund_amount,
        resolution=body.resolution,
    )
    await db.commit()
    return await _load_dispute(db, dispute_id)


# --- Users -------------------------------------------------------------------------------


async def _load_user(db: DbSession, user_id: int) -> User:
    result = await db.execute(
        select(User)
        .options(selectinload(User.profile))
        .where(User.id == user_id)
        .execution_options(populate_existing=True)
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("/users", response_model=AdminUserPage)
async def list_users(_: AdminUser, db: DbSession, filters: Annotated[UserFilters, Query()]) -> AdminUserPage:
    query = select(User)
    if filters.query:
        pattern = f"%{filters.query}%"
        names = select(Profile.user_id).where(Profile.full_name.ilike(pattern))
        query = query.where(or_(User.email.ilike(pattern), User.id.in_(names)))
    if filters.role is not None:
        query = query.where(User.role == filters.role)
    if filters.status is not None:
        query = query.where(User.status == filters.status)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.execute(
        query.options(selectinload(User.profile))
        .order_by(User.created_at.desc(), User.id.desc())
        .offset(filters.offset)
        .limit(filters.limit)
    )
    items = [UserWithProfile.model_validate(u) for u in result.scalars().all()]
    return AdminUserPage.build(items, total, filters)


@router.get("/users/{user_id}", response_model=UserWithProfile)
async def get_user(user_id: int, _: AdminUser, db: DbSession) -> User:
    return await _load_user(db, user_id)


@router.post("/users/{user_id}/suspend", response_model=UserWithProfile)
async def suspend_user(user_id: int, body: SuspendRequest, admin: AdminUser, db: DbSession) -> User:
    user = await _load_user(db, user_id)
    if user.role == UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admins cannot be suspended here")
    user.status = UserStatus.SUSPENDED
    # Access tokens stop working at once (every request checks the status); this ends sessions.
    await revoke_all_refresh_tokens(db, user.id)
    # Their published gigs leave the marketplace; a moderator re-approves them on reactivation.
    gigs = await db.execute(
        select(Gig).where(Gig.seller_id == user.id, Gig.status.in_([GigStatus.ACTIVE, GigStatus.PAUSED]))
    )
    for gig in gigs.scalars().all():
        gig.status = GigStatus.PAUSED
    notify(
        db,
        user_id=user.id,
        type="account_suspended",
        title="Account Suspended",
        message=f"Your account was suspended: {body.reason[:200]}",
        params={"reason": body.reason[:200]},
    )
    audit.record(db, admin, "user.suspend", "user", user.id, email=user.email, reason=body.reason)
    await db.commit()
    return await _load_user(db, user.id)


@router.post("/users/{user_id}/reactivate", response_model=UserWithProfile)
async def reactivate_user(user_id: int, admin: AdminUser, db: DbSession) -> User:
    user = await _load_user(db, user_id)
    if user.status != UserStatus.SUSPENDED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is not suspended")
    may_sign_in = user.is_verified or not settings.REQUIRE_EMAIL_VERIFICATION
    user.status = UserStatus.ACTIVE if may_sign_in else UserStatus.PENDING_VERIFICATION
    audit.record(db, admin, "user.reactivate", "user", user.id, email=user.email)
    await db.commit()
    return await _load_user(db, user.id)


# --- Finance -----------------------------------------------------------------------------


@router.get("/finance/reconcile", response_model=ReconciliationResponse)
async def reconcile_books(_: AdminUser, db: DbSession) -> ReconciliationResponse:
    """Check the ledger against orders, refunds and payouts. The worker also runs this daily."""
    report = await ledger.reconcile(db)
    return ReconciliationResponse(ok=report.ok, problems=report.problems, balances=report.balances)


@router.get("/finance/refunds", response_model=RefundPage)
async def list_refunds(_: AdminUser, db: DbSession, filters: Annotated[RefundFilters, Query()]) -> RefundPage:
    query = select(Refund)
    if filters.status is not None:
        query = query.where(Refund.status == filters.status)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.execute(
        query.order_by(Refund.created_at.desc(), Refund.id.desc()).offset(filters.offset).limit(filters.limit)
    )
    return RefundPage.build(
        [RefundResponse.model_validate(r) for r in result.scalars().all()], total, filters
    )


@router.post("/finance/refunds/{refund_id}/retry", response_model=RefundResponse)
async def retry_refund(refund_id: int, admin: AdminUser, db: DbSession) -> Refund:
    """Put a refund that ran out of attempts back in the worker's queue."""
    refund = await db.get(Refund, refund_id, with_for_update=True)
    if refund is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Refund not found")
    if refund.status != RefundStatus.FAILED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Refund is {refund.status}")
    refund.status = RefundStatus.PENDING
    refund.attempts = 0
    audit.record(db, admin, "refund.retry", "order", refund.order_id, refund=refund.id, amount=refund.amount)
    await db.commit()
    await db.refresh(refund)
    return refund

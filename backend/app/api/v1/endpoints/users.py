from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.api.v1.endpoints.media import require_own_media
from app.api.v1.serializers import gig_list_item, gig_list_options, review_list_item
from app.domain.marketplace import Gig, GigStatus, Review
from app.domain.user import Profile, User, UserRole
from app.schemas.common import PageParams
from app.schemas.gig import GigListPage
from app.schemas.review import ReviewPage
from app.schemas.user import ProfileResponse, ProfileUpdate, PublicUserWithProfile

router = APIRouter()


async def _get_profile(db: DbSession, user_id: int) -> Profile:
    result = await db.execute(select(Profile).where(Profile.user_id == user_id))
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


@router.get("/me/profile", response_model=ProfileResponse)
async def get_my_profile(current_user: CurrentUser, db: DbSession) -> Profile:
    return await _get_profile(db, current_user.id)


@router.patch("/me/profile", response_model=ProfileResponse)
async def update_my_profile(profile_data: ProfileUpdate, current_user: CurrentUser, db: DbSession) -> Profile:
    profile = await _get_profile(db, current_user.id)
    await require_own_media(db, current_user.id, [profile_data.avatar_url])
    for field, value in profile_data.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    await db.commit()
    await db.refresh(profile)
    return profile


async def _get_user(db: DbSession, user_id: int) -> User:
    result = await db.execute(select(User).options(selectinload(User.profile)).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("/{user_id}", response_model=PublicUserWithProfile)
async def get_user_by_id(user_id: int, db: DbSession) -> PublicUserWithProfile:
    user = await _get_user(db, user_id)
    return PublicUserWithProfile(
        id=user.id,
        role=user.role,
        created_at=user.created_at,
        profile=ProfileResponse.model_validate(user.profile) if user.profile else None,
    )


@router.get("/{user_id}/gigs", response_model=GigListPage)
async def get_user_gigs(user_id: int, db: DbSession, params: Annotated[PageParams, Query()]) -> GigListPage:
    user = await _get_user(db, user_id)
    if user.role != UserRole.SELLER:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User is not a seller")

    where = (Gig.seller_id == user_id, Gig.status == GigStatus.ACTIVE)
    total = (await db.execute(select(func.count(Gig.id)).where(*where))).scalar_one()
    result = await db.execute(
        select(Gig)
        .options(*gig_list_options())
        .where(*where)
        .order_by(Gig.created_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    )
    items = [gig_list_item(gig) for gig in result.scalars().all()]
    return GigListPage.build(items, total, params)


@router.get("/{user_id}/reviews", response_model=ReviewPage)
async def get_user_reviews(user_id: int, db: DbSession, params: Annotated[PageParams, Query()]) -> ReviewPage:
    await _get_user(db, user_id)
    where = (Review.seller_id == user_id, Review.is_public.is_(True))
    total = (await db.execute(select(func.count(Review.id)).where(*where))).scalar_one()
    result = await db.execute(
        select(Review)
        .options(selectinload(Review.reviewer).selectinload(User.profile))
        .where(*where)
        .order_by(Review.created_at.desc())
        .offset(params.offset)
        .limit(params.limit)
    )
    items = [review_list_item(review) for review in result.scalars().all()]
    return ReviewPage.build(items, total, params)

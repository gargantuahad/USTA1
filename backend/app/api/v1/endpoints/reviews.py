from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.api.rate_limit import user_rate_limit
from app.api.v1.serializers import review_list_item
from app.application.notifications import notify
from app.domain.marketplace import Gig, Order, OrderStatus, Review
from app.domain.user import Profile, User, UserRole
from app.schemas.common import PageParams
from app.schemas.review import (
    ReviewCreate,
    ReviewPage,
    ReviewReply,
    ReviewResponse,
    ReviewStats,
    ReviewUpdate,
)
from app.utils.time import utcnow

router = APIRouter()


async def _recalculate_ratings(db: AsyncSession, gig_id: int, seller_id: int) -> None:
    """Recompute the cached rating and count on the gig and on the seller's profile.

    Call after the review change has been flushed, so the aggregates include it.
    """
    gig_avg, gig_count = (
        await db.execute(
            select(func.avg(Review.rating), func.count(Review.id)).where(
                Review.gig_id == gig_id, Review.is_public.is_(True)
            )
        )
    ).one()
    gig = await db.get(Gig, gig_id)
    if gig is not None:
        gig.rating = round(float(gig_avg), 2) if gig_avg is not None else 0.0
        gig.review_count = gig_count

    seller_avg, seller_count = (
        await db.execute(
            select(func.avg(Review.rating), func.count(Review.id)).where(
                Review.seller_id == seller_id, Review.is_public.is_(True)
            )
        )
    ).one()
    profile = (await db.execute(select(Profile).where(Profile.user_id == seller_id))).scalar_one_or_none()
    if profile is not None:
        profile.rating = round(float(seller_avg), 2) if seller_avg is not None else 0.0
        profile.review_count = seller_count


@router.post(
    "",
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(user_rate_limit("create-review", limit=20, window_seconds=3600))],
)
async def create_review(review_data: ReviewCreate, current_user: CurrentUser, db: DbSession) -> Review:
    result = await db.execute(
        select(Order).options(selectinload(Order.gig)).where(Order.id == review_data.order_id)
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only buyer can leave review")
    if order.status != OrderStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Can only review completed orders"
        )

    review = Review(
        order_id=order.id,
        gig_id=order.gig_id,
        reviewer_id=current_user.id,
        seller_id=order.seller_id,
        rating=review_data.rating,
        comment=review_data.comment,
    )
    db.add(review)
    try:
        await db.flush()  # assigns review.id and makes it count in the aggregates below
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Review already exists for this order"
        ) from None

    await _recalculate_ratings(db, order.gig_id, order.seller_id)
    notify(
        db,
        user_id=order.seller_id,
        type="new_review",
        title="New Review Received",
        message=f"You received a {review_data.rating}-star review for '{order.gig.title}'",
        params={"rating": review_data.rating, "gig": order.gig.title},
        entity_type="review",
        entity_id=review.id,
        action_url=f"/gigs/{order.gig_id}",
    )
    await db.commit()
    return review


async def _review_page(
    db: AsyncSession, where: tuple[ColumnElement[bool], ...], params: PageParams
) -> ReviewPage:
    total = (await db.execute(select(func.count(Review.id)).where(*where))).scalar_one()
    result = await db.execute(
        select(Review)
        .options(selectinload(Review.reviewer).selectinload(User.profile))
        .where(*where)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    )
    items = [review_list_item(review) for review in result.scalars().all()]
    return ReviewPage.build(items, total, params)


@router.get("/gig/{gig_id}", response_model=ReviewPage)
async def get_gig_reviews(gig_id: int, db: DbSession, params: Annotated[PageParams, Query()]) -> ReviewPage:
    if await db.get(Gig, gig_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    return await _review_page(db, (Review.gig_id == gig_id, Review.is_public.is_(True)), params)


async def _get_seller(db: AsyncSession, seller_id: int) -> User:
    seller = await db.get(User, seller_id)
    if seller is None or seller.role != UserRole.SELLER:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Seller not found")
    return seller


@router.get("/seller/{seller_id}", response_model=ReviewPage)
async def get_seller_reviews(
    seller_id: int, db: DbSession, params: Annotated[PageParams, Query()]
) -> ReviewPage:
    await _get_seller(db, seller_id)
    return await _review_page(db, (Review.seller_id == seller_id, Review.is_public.is_(True)), params)


async def _distribution(db: AsyncSession, where: ColumnElement[bool]) -> dict[int, int]:
    result = await db.execute(
        select(Review.rating, func.count(Review.id))
        .where(where, Review.is_public.is_(True))
        .group_by(Review.rating)
    )
    counts = {rating: count for rating, count in result.tuples().all()}
    return {rating: counts.get(rating, 0) for rating in range(1, 6)}


@router.get("/stats/gig/{gig_id}", response_model=ReviewStats)
async def get_gig_review_stats(gig_id: int, db: DbSession) -> ReviewStats:
    gig = await db.get(Gig, gig_id)
    if gig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    return ReviewStats(
        average_rating=gig.rating,
        total_reviews=gig.review_count,
        rating_distribution=await _distribution(db, Review.gig_id == gig_id),
    )


@router.get("/stats/seller/{seller_id}", response_model=ReviewStats)
async def get_seller_review_stats(seller_id: int, db: DbSession) -> ReviewStats:
    await _get_seller(db, seller_id)
    profile = (await db.execute(select(Profile).where(Profile.user_id == seller_id))).scalar_one_or_none()
    return ReviewStats(
        average_rating=profile.rating if profile else 0.0,
        total_reviews=profile.review_count if profile else 0,
        rating_distribution=await _distribution(db, Review.seller_id == seller_id),
    )


async def _get_review(db: AsyncSession, review_id: int) -> Review:
    review = await db.get(Review, review_id)
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    return review


@router.patch("/{review_id}", response_model=ReviewResponse)
async def update_review(
    review_id: int, review_data: ReviewUpdate, current_user: CurrentUser, db: DbSession
) -> Review:
    review = await _get_review(db, review_id)
    if review.reviewer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to update this review"
        )
    for field, value in review_data.model_dump(exclude_unset=True).items():
        setattr(review, field, value)
    await db.flush()
    await _recalculate_ratings(db, review.gig_id, review.seller_id)
    await db.commit()
    return review


@router.post("/{review_id}/response", response_model=ReviewResponse)
async def respond_to_review(
    review_id: int, reply: ReviewReply, current_user: CurrentUser, db: DbSession
) -> Review:
    review = await _get_review(db, review_id)
    if review.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only seller can respond to review")
    if review.seller_response:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Response already exists")
    review.seller_response = reply.response
    review.seller_responded_at = utcnow()
    await db.commit()
    return review

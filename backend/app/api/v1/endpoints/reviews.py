from typing import Annotated, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.domain.user import User, UserRole, UserStatus, Profile
from app.domain.gig import Gig, GigStatus, Order, OrderStatus, Review
from app.schemas.review import ReviewCreate, ReviewUpdate, ReviewResponse, ReviewListItem, ReviewStats
from app.api.v1.endpoints.auth import get_current_active_user, require_role

router = APIRouter()


@router.post("", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_review(
    review_data: ReviewCreate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify order exists and is completed
    result = await db.execute(
        select(Order)
        .options(selectinload(Order.gig))
        .where(Order.id == review_data.order_id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check if user is the buyer
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only buyer can leave review")
    
    # Check if order is completed
    if order.status != OrderStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Can only review completed orders")
    
    # Check if review already exists
    existing = await db.execute(
        select(Review).where(Review.order_id == order.id, Review.reviewer_id == current_user.id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Review already exists for this order")
    
    # Create review
    review = Review(
        order_id=order.id,
        gig_id=order.gig_id,
        reviewer_id=current_user.id,
        seller_id=order.seller_id,
        rating=review_data.rating,
        comment=review_data.comment,
    )
    db.add(review)
    
    # Update gig rating
    gig_result = await db.execute(select(Gig).where(Gig.id == order.gig_id))
    gig = gig_result.scalar_one()
    
    # Recalculate average rating
    reviews_result = await db.execute(
        select(func.avg(Review.rating), func.count(Review.id))
        .where(Review.gig_id == gig.id, Review.is_public == True)
    )
    avg_rating, count = reviews_result.one()
    
    gig.rating = round(float(avg_rating), 2) if avg_rating else 0.0
    gig.review_count = count or 0
    
    # Update seller profile rating
    seller_reviews_result = await db.execute(
        select(func.avg(Review.rating), func.count(Review.id))
        .where(Review.seller_id == order.seller_id, Review.is_public == True)
    )
    seller_avg, seller_count = seller_reviews_result.one()
    
    profile_result = await db.execute(select(Profile).where(Profile.user_id == order.seller_id))
    profile = profile_result.scalar_one_or_none()
    if profile:
        profile.rating = round(float(seller_avg), 2) if seller_avg else 0.0
        profile.review_count = seller_count or 0
    
    # Notify seller
    notification = Notification(
        user_id=order.seller_id,
        type="new_review",
        title="New Review Received",
        message=f"You received a {review_data.rating}-star review for '{gig.title}'",
        related_entity_type="review",
        related_entity_id=review.id,
        action_url=f"/gigs/{gig.id}",
    )
    db.add(notification)
    
    await db.commit()
    await db.refresh(review)
    
    return ReviewResponse.model_validate(review)


@router.get("/gig/{gig_id}", response_model=List[ReviewListItem])
async def get_gig_reviews(
    gig_id: int,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify gig exists
    result = await db.execute(select(Gig).where(Gig.id == gig_id))
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found")
    
    offset = (page - 1) * limit
    result = await db.execute(
        select(Review)
        .where(Review.gig_id == gig_id, Review.is_public == True)
        .order_by(Review.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    reviews = result.scalars().all()
    
    items = []
    for review in reviews:
        reviewer_result = await db.execute(select(User).where(User.id == review.reviewer_id))
        reviewer = reviewer_result.scalar_one()
        profile_result = await db.execute(select(Profile).where(Profile.user_id == reviewer.id))
        profile = profile_result.scalar_one_or_none()
        
        items.append(ReviewListItem(
            id=review.id,
            order_id=review.order_id,
            gig_id=review.gig_id,
            reviewer_id=review.reviewer_id,
            rating=review.rating,
            comment=review.comment,
            created_at=review.created_at,
            reviewer_name=profile.full_name if profile else reviewer.email,
            reviewer_avatar=profile.avatar_url if profile else None,
        ))
    
    return items


@router.get("/seller/{seller_id}", response_model=List[ReviewListItem])
async def get_seller_reviews(
    seller_id: int,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify seller exists
    result = await db.execute(select(User).where(User.id == seller_id, User.role == UserRole.SELLER))
    seller = result.scalar_one_or_none()
    if not seller:
        raise HTTPException(status_code=404, detail="Seller not found")
    
    offset = (page - 1) * limit
    result = await db.execute(
        select(Review)
        .where(Review.seller_id == seller_id, Review.is_public == True)
        .order_by(Review.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    reviews = result.scalars().all()
    
    items = []
    for review in reviews:
        reviewer_result = await db.execute(select(User).where(User.id == review.reviewer_id))
        reviewer = reviewer_result.scalar_one()
        profile_result = await db.execute(select(Profile).where(Profile.user_id == reviewer.id))
        profile = profile_result.scalar_one_or_none()
        
        items.append(ReviewListItem(
            id=review.id,
            order_id=review.order_id,
            gig_id=review.gig_id,
            reviewer_id=review.reviewer_id,
            rating=review.rating,
            comment=review.comment,
            created_at=review.created_at,
            reviewer_name=profile.full_name if profile else reviewer.email,
            reviewer_avatar=profile.avatar_url if profile else None,
        ))
    
    return items


@router.get("/stats/gig/{gig_id}", response_model=ReviewStats)
async def get_gig_review_stats(
    gig_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Gig).where(Gig.id == gig_id))
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found")
    
    # Get rating distribution
    dist_result = await db.execute(
        select(Review.rating, func.count(Review.id))
        .where(Review.gig_id == gig_id, Review.is_public == True)
        .group_by(Review.rating)
    )
    distribution = {r: c for r, c in dist_result.all()}
    
    # Ensure all ratings 1-5 are present
    for i in range(1, 6):
        if i not in distribution:
            distribution[i] = 0
    
    return ReviewStats(
        average_rating=gig.rating,
        total_reviews=gig.review_count,
        rating_distribution=distribution,
    )


@router.get("/stats/seller/{seller_id}", response_model=ReviewStats)
async def get_seller_review_stats(
    seller_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(User).where(User.id == seller_id, User.role == UserRole.SELLER))
    seller = result.scalar_one_or_none()
    if not seller:
        raise HTTPException(status_code=404, detail="Seller not found")
    
    profile_result = await db.execute(select(Profile).where(Profile.user_id == seller_id))
    profile = profile_result.scalar_one_or_none()
    
    # Get rating distribution
    dist_result = await db.execute(
        select(Review.rating, func.count(Review.id))
        .where(Review.seller_id == seller_id, Review.is_public == True)
        .group_by(Review.rating)
    )
    distribution = {r: c for r, c in dist_result.all()}
    
    for i in range(1, 6):
        if i not in distribution:
            distribution[i] = 0
    
    return ReviewStats(
        average_rating=profile.rating if profile else 0.0,
        total_reviews=profile.review_count if profile else 0,
        rating_distribution=distribution,
    )


@router.patch("/{review_id}", response_model=ReviewResponse)
async def update_review(
    review_id: int,
    review_data: ReviewUpdate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Review).where(Review.id == review_id))
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    if review.reviewer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to update this review")
    
    update_data = review_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(review, field, value)
    
    await db.commit()
    await db.refresh(review)
    
    return ReviewResponse.model_validate(review)


@router.post("/{review_id}/response", response_model=ReviewResponse)
async def respond_to_review(
    review_id: int,
    response: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Review).where(Review.id == review_id))
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    if review.seller_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only seller can respond to review")
    
    if review.seller_response:
        raise HTTPException(status_code=400, detail="Response already exists")
    
    review.seller_response = response
    review.seller_responded_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(review)
    
    return ReviewResponse.model_validate(review)
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.domain.user import User, UserRole, UserStatus, Profile
from app.schemas.user import UserResponse, UserWithProfile, ProfileResponse, ProfileUpdate
from app.api.v1.endpoints.auth import get_current_active_user, require_role

router = APIRouter()


@router.get("/me/profile", response_model=ProfileResponse)
async def get_my_profile(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Profile).where(Profile.user_id == current_user.id))
    profile = result.scalar_one_or_none()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    
    return ProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        full_name=profile.full_name,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
        country=profile.country,
        city=profile.city,
        languages=profile.languages,
        seller_level=profile.seller_level,
        rating=profile.rating,
        review_count=profile.review_count,
        completed_orders=profile.completed_orders,
        response_time_hours=profile.response_time_hours,
        on_time_delivery_rate=profile.on_time_delivery_rate,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


@router.patch("/me/profile", response_model=ProfileResponse)
async def update_my_profile(
    profile_data: ProfileUpdate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Profile).where(Profile.user_id == current_user.id))
    profile = result.scalar_one_or_none()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    
    update_data = profile_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(profile, field, value)
    
    await db.commit()
    await db.refresh(profile)
    
    return ProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        full_name=profile.full_name,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
        country=profile.country,
        city=profile.city,
        languages=profile.languages,
        seller_level=profile.seller_level,
        rating=profile.rating,
        review_count=profile.review_count,
        completed_orders=profile.completed_orders,
        response_time_hours=profile.response_time_hours,
        on_time_delivery_rate=profile.on_time_delivery_rate,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


@router.get("/{user_id}", response_model=UserWithProfile)
async def get_user_by_id(
    user_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(User)
        .options(selectinload(User.profile))
        .where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return UserWithProfile(
        id=user.id,
        email=user.email,
        role=user.role,
        status=user.status,
        is_verified=user.is_verified,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
        profile=ProfileResponse(
            id=user.profile.id,
            user_id=user.profile.user_id,
            full_name=user.profile.full_name,
            avatar_url=user.profile.avatar_url,
            bio=user.profile.bio,
            country=user.profile.country,
            city=user.profile.city,
            languages=user.profile.languages,
            seller_level=user.profile.seller_level,
            rating=user.profile.rating,
            review_count=user.profile.review_count,
            completed_orders=user.profile.completed_orders,
            response_time_hours=user.profile.response_time_hours,
            on_time_delivery_rate=user.profile.on_time_delivery_rate,
            created_at=user.profile.created_at,
            updated_at=user.profile.updated_at,
        ) if user.profile else None
    )


@router.get("/{user_id}/gigs")
async def get_user_gigs(
    user_id: int,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from app.domain.gig import Gig, GigStatus
    from app.schemas.marketplace import GigListItem
    
    # Check user exists and is a seller
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if user.role != UserRole.SELLER:
        raise HTTPException(status_code=400, detail="User is not a seller")
    
    # Get gigs
    offset = (page - 1) * limit
    result = await db.execute(
        select(Gig)
        .where(Gig.seller_id == user_id, Gig.status == GigStatus.ACTIVE)
        .order_by(Gig.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    gigs = result.scalars().all()
    
    # Get total count
    total_result = await db.execute(
        select(func.count(Gig.id)).where(Gig.seller_id == user_id, Gig.status == GigStatus.ACTIVE)
    )
    total = total_result.scalar()
    
    items = []
    for gig in gigs:
        # Get main image
        main_image = gig.gallery_images[0] if gig.gallery_images else None
        
        # Get min price from packages
        min_price = min(p.price for p in gig.packages) if gig.packages else 0
        currency = gig.packages[0].currency if gig.packages else "KZT"
        
        items.append(GigListItem(
            id=gig.id,
            title=gig.title,
            description=gig.description,
            seller_id=gig.seller_id,
            category_id=gig.category_id,
            status=gig.status,
            rating=gig.rating,
            review_count=gig.review_count,
            view_count=gig.view_count,
            min_price=min_price,
            currency=currency,
            delivery_days=gig.delivery_time_days,
            tags=gig.tags,
            main_image=main_image,
            seller_name=user.profile.full_name if user.profile else user.email,
            seller_avatar=user.profile.avatar_url if user.profile else None,
            seller_level=user.profile.seller_level if user.profile else 0,
            created_at=gig.created_at,
        ))
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": (total + limit - 1) // limit,
    }


@router.get("/{user_id}/reviews")
async def get_user_reviews(
    user_id: int,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from app.domain.gig import Review
    from app.schemas.review import ReviewListItem
    
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    offset = (page - 1) * limit
    result = await db.execute(
        select(Review)
        .where(Review.seller_id == user_id, Review.is_public == True)
        .order_by(Review.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    reviews = result.scalars().all()
    
    total_result = await db.execute(
        select(func.count(Review.id)).where(Review.seller_id == user_id, Review.is_public == True)
    )
    total = total_result.scalar()
    
    items = []
    for review in reviews:
        reviewer_result = await db.execute(select(User).where(User.id == review.reviewer_id))
        reviewer = reviewer_result.scalar_one()
        reviewer_profile_result = await db.execute(select(Profile).where(Profile.user_id == reviewer.id))
        reviewer_profile = reviewer_profile_result.scalar_one_or_none()
        
        items.append(ReviewListItem(
            id=review.id,
            order_id=review.order_id,
            gig_id=review.gig_id,
            reviewer_id=review.reviewer_id,
            rating=review.rating,
            comment=review.comment,
            created_at=review.created_at,
            reviewer_name=reviewer_profile.full_name if reviewer_profile else reviewer.email,
            reviewer_avatar=reviewer_profile.avatar_url if reviewer_profile else None,
        ))
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": (total + limit - 1) // limit,
    }
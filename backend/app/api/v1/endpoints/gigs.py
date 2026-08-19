from typing import Annotated, List
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, and_
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.domain.user import User, UserRole, UserStatus, Profile
from app.domain.gig import Gig, GigStatus, Category, GigPackage, PackageType, GigImage, GigFAQ, GigRequirement
from app.schemas.gig import (
    GigCreate, GigUpdate, GigResponse, GigListItem, GigDetail,
    GigSearchFilters, GigSearchResponse, GigStatusUpdate,
    CategoryCreate, CategoryUpdate, CategoryResponse,
    GigPackageCreate, GigPackageUpdate, GigPackageResponse,
)
from app.api.v1.endpoints.auth import get_current_active_user, require_role

router = APIRouter()


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    category_data: CategoryCreate,
    current_user: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    category = Category(**category_data.model_dump())
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return CategoryResponse.model_validate(category)


@router.get("/categories", response_model=List[CategoryResponse])
async def get_categories(
    parent_id: Annotated[Optional[int], Query()] = None,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    query = select(Category).where(Category.is_active == True)
    if parent_id is not None:
        query = query.where(Category.parent_id == parent_id)
    else:
        query = query.where(Category.parent_id.is_(None))
    
    query = query.order_by(Category.sort_order, Category.name)
    result = await db.execute(query)
    categories = result.scalars().all()
    
    return [CategoryResponse.model_validate(c) for c in categories]


@router.get("/categories/{category_id}", response_model=CategoryResponse)
async def get_category(
    category_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Category).options(selectinload(Category.children)).where(Category.id == category_id)
    )
    category = result.scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    return CategoryResponse.model_validate(category)


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: int,
    category_data: CategoryUpdate,
    current_user: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Category).where(Category.id == category_id))
    category = result.scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    update_data = category_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(category, field, value)
    
    await db.commit()
    await db.refresh(category)
    return CategoryResponse.model_validate(category)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    current_user: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Category).where(Category.id == category_id))
    category = result.scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    await db.delete(category)
    await db.commit()


@router.post("", response_model=GigResponse, status_code=status.HTTP_201_CREATED)
async def create_gig(
    gig_data: GigCreate,
    current_user: Annotated[User, Depends(require_role(UserRole.SELLER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify category exists
    result = await db.execute(select(Category).where(Category.id == gig_data.category_id))
    category = result.scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    # Create gig
    gig_dict = gig_data.model_dump(exclude={"packages", "images", "faqs", "requirements"})
    gig = Gig(**gig_dict, seller_id=current_user.id, status=GigStatus.DRAFT)
    db.add(gig)
    await db.flush()
    
    # Create packages
    for i, pkg_data in enumerate(gig_data.packages):
        pkg = GigPackage(**pkg_data.model_dump(), gig_id=gig.id, sort_order=i)
        db.add(pkg)
    
    # Create images
    for i, img_data in enumerate(gig_data.images):
        img = GigImage(**img_data.model_dump(), gig_id=gig.id, sort_order=i)
        db.add(img)
    
    # Create FAQs
    for i, faq_data in enumerate(gig_data.faqs):
        faq = GigFAQ(**faq_data.model_dump(), gig_id=gig.id, sort_order=i)
        db.add(faq)
    
    # Create requirements
    for i, req_data in enumerate(gig_data.requirements):
        req = GigRequirement(**req_data.model_dump(), gig_id=gig.id, sort_order=i)
        db.add(req)
    
    await db.commit()
    await db.refresh(gig)
    
    # Load relationships for response
    result = await db.execute(
        select(Gig)
        .options(
            selectinload(Gig.packages),
            selectinload(Gig.images),
            selectinload(Gig.faqs),
            selectinload(Gig.requirements),
            selectinload(Gig.category),
            selectinload(Gig.seller).selectinload(User.profile),
        )
        .where(Gig.id == gig.id)
    )
    gig = result.scalar_one()
    
    return GigResponse.model_validate(gig)


@router.get("", response_model=GigSearchResponse)
async def search_gigs(
    filters: Annotated[GigSearchFilters, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    query = select(Gig).where(Gig.status == GigStatus.ACTIVE)
    
    # Apply filters
    if filters.query:
        query = query.where(
            or_(
                Gig.title.ilike(f"%{filters.query}%"),
                Gig.description.ilike(f"%{filters.query}%"),
                Gig.tags.contains([filters.query]),
            )
        )
    
    if filters.category_id:
        query = query.where(Gig.category_id == filters.category_id)
    
    if filters.min_price is not None or filters.max_price is not None:
        # Join with packages to filter by price
        from app.domain.gig import GigPackage
        subquery = select(GigPackage.gig_id).where(GigPackage.is_active == True)
        if filters.min_price is not None:
            subquery = subquery.where(GigPackage.price >= filters.min_price)
        if filters.max_price is not None:
            subquery = subquery.where(GigPackage.price <= filters.max_price)
        query = query.where(Gig.id.in_(subquery))
    
    if filters.delivery_days:
        query = query.where(Gig.delivery_time_days <= filters.delivery_days)
    
    if filters.seller_level is not None:
        query = query.join(User.profile).where(Profile.seller_level >= filters.seller_level)
    
    if filters.min_rating is not None:
        query = query.where(Gig.rating >= filters.min_rating)
    
    if filters.tags:
        query = query.where(Gig.tags.contains(filters.tags))
    
    # Apply sorting
    if filters.sort_by == "price_asc":
        query = query.join(GigPackage).where(GigPackage.is_active == True).order_by(GigPackage.price.asc())
    elif filters.sort_by == "price_desc":
        query = query.join(GigPackage).where(GigPackage.is_active == True).order_by(GigPackage.price.desc())
    elif filters.sort_by == "rating":
        query = query.order_by(Gig.rating.desc())
    elif filters.sort_by == "newest":
        query = query.order_by(Gig.created_at.desc())
    elif filters.sort_by == "delivery_time":
        query = query.order_by(Gig.delivery_time_days.asc())
    else:  # relevance
        query = query.order_by(Gig.rating.desc(), Gig.review_count.desc(), Gig.created_at.desc())
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # Paginate
    offset = (filters.page - 1) * filters.limit
    query = query.offset(offset).limit(filters.limit)
    
    # Execute with relationships
    query = query.options(
        selectinload(Gig.category),
        selectinload(Gig.seller).selectinload(User.profile),
        selectinload(Gig.packages),
        selectinload(Gig.images),
    )
    
    result = await db.execute(query)
    gigs = result.scalars().all()
    
    items = []
    for gig in gigs:
        main_image = gig.images[0].url if gig.images else (gig.gallery_images[0] if gig.gallery_images else None)
        min_price = min(p.price for p in gig.packages if p.is_active) if gig.packages else 0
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
            seller_name=gig.seller.profile.full_name if gig.seller.profile else gig.seller.email,
            seller_avatar=gig.seller.profile.avatar_url if gig.seller.profile else None,
            seller_level=gig.seller.profile.seller_level if gig.seller.profile else 0,
            created_at=gig.created_at,
        ))
    
    # Get categories for filter sidebar
    cat_result = await db.execute(select(Category).where(Category.is_active == True, Category.parent_id.is_(None)))
    categories = cat_result.scalars().all()
    
    return GigSearchResponse(
        items=items,
        total=total,
        page=filters.page,
        limit=filters.limit,
        total_pages=(total + filters.limit - 1) // filters.limit,
        filters=filters,
        categories=[CategoryResponse.model_validate(c) for c in categories],
    )


@router.get("/{gig_id}", response_model=GigDetail)
async def get_gig(
    gig_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Gig)
        .options(
            selectinload(Gig.packages),
            selectinload(Gig.images),
            selectinload(Gig.faqs),
            selectinload(Gig.requirements),
            selectinload(Gig.category),
            selectinload(Gig.seller).selectinload(User.profile),
        )
        .where(Gig.id == gig_id)
    )
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found")
    
    # Increment view count
    gig.view_count += 1
    await db.commit()
    
    return GigDetail.model_validate(gig)


@router.patch("/{gig_id}", response_model=GigResponse)
async def update_gig(
    gig_id: int,
    gig_data: GigUpdate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Gig).where(Gig.id == gig_id)
    )
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found")
    
    if gig.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized to update this gig")
    
    update_data = gig_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(gig, field, value)
    
    await db.commit()
    await db.refresh(gig)
    
    # Reload with relationships
    result = await db.execute(
        select(Gig)
        .options(
            selectinload(Gig.packages),
            selectinload(Gig.images),
            selectinload(Gig.faqs),
            selectinload(Gig.requirements),
            selectinload(Gig.category),
            selectinload(Gig.seller).selectinload(User.profile),
        )
        .where(Gig.id == gig.id)
    )
    gig = result.scalar_one()
    
    return GigResponse.model_validate(gig)


@router.patch("/{gig_id}/status", response_model=GigResponse)
async def update_gig_status(
    gig_id: int,
    status_data: GigStatusUpdate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Gig).where(Gig.id == gig_id))
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found")
    
    if gig.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    gig.status = status_data.status
    await db.commit()
    await db.refresh(gig)
    
    return GigResponse.model_validate(gig)


@router.delete("/{gig_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_gig(
    gig_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Gig).where(Gig.id == gig_id))
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found")
    
    if gig.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    gig.status = GigStatus.DELETED
    await db.commit()


@router.post("/{gig_id}/packages", response_model=GigPackageResponse, status_code=status.HTTP_201_CREATED)
async def add_gig_package(
    gig_id: int,
    package_data: GigPackageCreate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Gig).where(Gig.id == gig_id))
    gig = result.scalar_one_or_none()
    if not gig:
        raise HTTPException(status_code=404, detail="Gig not found")
    
    if gig.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Check package type not already exists
    existing = await db.execute(
        select(GigPackage).where(GigPackage.gig_id == gig_id, GigPackage.type == package_data.type)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail=f"Package type {package_data.type} already exists")
    
    package = GigPackage(**package_data.model_dump(), gig_id=gig_id)
    db.add(package)
    await db.commit()
    await db.refresh(package)
    
    return GigPackageResponse.model_validate(package)


@router.patch("/{gig_id}/packages/{package_id}", response_model=GigPackageResponse)
async def update_gig_package(
    gig_id: int,
    package_id: int,
    package_data: GigPackageUpdate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(GigPackage).where(GigPackage.id == package_id, GigPackage.gig_id == gig_id)
    )
    package = result.scalar_one_or_none()
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")
    
    gig_result = await db.execute(select(Gig).where(Gig.id == gig_id))
    gig = gig_result.scalar_one()
    if gig.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    update_data = package_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(package, field, value)
    
    await db.commit()
    await db.refresh(package)
    
    return GigPackageResponse.model_validate(package)


@router.delete("/{gig_id}/packages/{package_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_gig_package(
    gig_id: int,
    package_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(GigPackage).where(GigPackage.id == package_id, GigPackage.gig_id == gig_id)
    )
    package = result.scalar_one_or_none()
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")
    
    gig_result = await db.execute(select(Gig).where(Gig.id == gig_id))
    gig = gig_result.scalar_one()
    if gig.seller_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    await db.delete(package)
    await db.commit()
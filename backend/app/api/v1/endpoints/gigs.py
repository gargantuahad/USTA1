from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import Select, delete, exists, func, or_, select, text, update
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.strategy_options import _AbstractLoad

from app.api.deps import CurrentUser, DbSession, OptionalUser, SellerUser
from app.api.v1.endpoints.media import require_own_media
from app.api.v1.serializers import gig_list_item, gig_list_options
from app.domain.marketplace import Category, Gig, GigImage, GigPackage, GigStatus, Order
from app.domain.user import Profile, User, UserRole
from app.schemas.gig import (
    CategoryResponse,
    GigCreate,
    GigListPage,
    GigPackageCreate,
    GigPackageResponse,
    GigPackageUpdate,
    GigResponse,
    GigSearchFilters,
    GigSearchResponse,
    GigStatusUpdate,
    GigUpdate,
    MyGigFilters,
)

router = APIRouter()


def gig_detail_options() -> list[_AbstractLoad]:
    """Loader options required by `GigResponse`."""
    return [
        selectinload(Gig.packages),
        selectinload(Gig.images),
        selectinload(Gig.category),
        selectinload(Gig.seller).selectinload(User.profile),
    ]


async def load_gig_detail(db: DbSession, gig_id: int) -> Gig:
    result = await db.execute(
        select(Gig)
        .options(*gig_detail_options())
        .where(Gig.id == gig_id)
        .execution_options(populate_existing=True)
    )
    gig = result.scalar_one_or_none()
    if gig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    return gig


# Status changes a seller may make on their own gig. Everything else needs a moderator.
SELLER_GIG_TRANSITIONS: dict[GigStatus, frozenset[GigStatus]] = {
    GigStatus.DRAFT: frozenset({GigStatus.PENDING_REVIEW}),
    GigStatus.REJECTED: frozenset({GigStatus.PENDING_REVIEW}),
    GigStatus.PENDING_REVIEW: frozenset({GigStatus.DRAFT}),
    GigStatus.ACTIVE: frozenset({GigStatus.PAUSED}),
    GigStatus.PAUSED: frozenset({GigStatus.ACTIVE}),
}


def _moderated_content(gig: Gig) -> list[Any]:
    """What a moderator approved: every text and picture buyers see. Prices and terms are the
    seller's business. Needs packages and images loaded."""
    return [
        *(gig.title, gig.description, gig.short_description, gig.tags, gig.faq, gig.video_url),
        [image.url for image in sorted(gig.images, key=lambda i: i.sort_order)],
        sorted((p.type, p.title, p.description, p.features) for p in gig.packages if p.is_active),
    ]


async def _save_edit(db: DbSession, gig: Gig, before: list[Any], user: User) -> Gig:
    """Commit an edit. If it changed approved content of a published gig, moderation comes first."""
    await db.flush()
    gig = await load_gig_detail(db, gig.id)
    published = gig.status in (GigStatus.ACTIVE, GigStatus.PAUSED)
    if published and user.role != UserRole.ADMIN and _moderated_content(gig) != before:
        gig.status = GigStatus.PENDING_REVIEW
    await db.commit()
    return await load_gig_detail(db, gig.id)


async def _get_owned_gig(db: DbSession, gig_id: int, user: User) -> Gig:
    gig = await db.get(Gig, gig_id)
    if gig is None or gig.status == GigStatus.DELETED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    if gig.seller_id != user.id and user.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")
    return gig


async def _ensure_category(db: DbSession, category_id: int) -> None:
    if await db.get(Category, category_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")


def _require_distinct_types(packages: list[GigPackageCreate]) -> None:
    if len({package.type for package in packages}) != len(packages):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate package type")


def _package(data: GigPackageCreate, sort_order: int) -> GigPackage:
    return GigPackage(**data.model_dump(), sort_order=sort_order)


@router.post("", response_model=GigResponse, status_code=status.HTTP_201_CREATED)
async def create_gig(gig_data: GigCreate, current_user: SellerUser, db: DbSession) -> Gig:
    await _ensure_category(db, gig_data.category_id)
    _require_distinct_types(gig_data.packages)
    await require_own_media(db, current_user.id, [*gig_data.images, gig_data.video_url])

    gig = Gig(
        **gig_data.model_dump(exclude={"packages", "images", "faq"}),
        faq=[item.model_dump() for item in gig_data.faq],
        seller_id=current_user.id,
        status=GigStatus.DRAFT,
    )
    gig.packages = [_package(p, i) for i, p in enumerate(gig_data.packages)]
    gig.images = [GigImage(url=url, sort_order=i) for i, url in enumerate(gig_data.images)]
    db.add(gig)
    await db.commit()
    return await load_gig_detail(db, gig.id)


def _apply_filters(query: Select[tuple[Gig]], filters: GigSearchFilters) -> Select[tuple[Gig]]:
    if filters.query:
        pattern = f"%{filters.query}%"
        query = query.where(
            or_(
                Gig.title.ilike(pattern),
                Gig.description.ilike(pattern),
                Gig.tags.contains([filters.query]),
            )
        )
    if filters.category_id is not None:
        query = query.where(Gig.category_id == filters.category_id)
    if filters.min_price is not None or filters.max_price is not None:
        packages = select(GigPackage.gig_id).where(GigPackage.is_active.is_(True))
        if filters.min_price is not None:
            packages = packages.where(GigPackage.price >= filters.min_price)
        if filters.max_price is not None:
            packages = packages.where(GigPackage.price <= filters.max_price)
        query = query.where(Gig.id.in_(packages))
    if filters.delivery_days is not None:
        query = query.where(Gig.delivery_time_days <= filters.delivery_days)
    if filters.seller_level is not None:
        sellers = select(Profile.user_id).where(Profile.seller_level >= filters.seller_level)
        query = query.where(Gig.seller_id.in_(sellers))
    if filters.min_rating is not None:
        query = query.where(Gig.rating >= filters.min_rating)
    if filters.tags:
        query = query.where(Gig.tags.contains(filters.tags))
    return query


def _apply_sort(query: Select[tuple[Gig]], sort_by: str) -> Select[tuple[Gig]]:
    # Cheapest active package per gig, as a correlated subquery (a join would duplicate gigs).
    min_price = (
        select(func.min(GigPackage.price))
        .where(GigPackage.gig_id == Gig.id, GigPackage.is_active.is_(True))
        .correlate(Gig)
        .scalar_subquery()
    )
    if sort_by == "price_asc":
        return query.order_by(min_price.asc().nulls_last(), Gig.id)
    if sort_by == "price_desc":
        return query.order_by(min_price.desc().nulls_last(), Gig.id)
    if sort_by == "rating":
        return query.order_by(Gig.rating.desc(), Gig.id)
    if sort_by == "newest":
        return query.order_by(Gig.created_at.desc(), Gig.id)
    if sort_by == "delivery_time":
        return query.order_by(Gig.delivery_time_days.asc(), Gig.id)
    return query.order_by(Gig.rating.desc(), Gig.review_count.desc(), Gig.created_at.desc(), Gig.id)


@router.get("", response_model=GigSearchResponse)
async def search_gigs(filters: Annotated[GigSearchFilters, Query()], db: DbSession) -> GigSearchResponse:
    query = _apply_filters(select(Gig).where(Gig.status == GigStatus.ACTIVE), filters)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()

    query = _apply_sort(query, filters.sort_by).offset(filters.offset).limit(filters.limit)
    result = await db.execute(query.options(*gig_list_options()))
    items = [gig_list_item(gig) for gig in result.scalars().all()]

    categories = await db.execute(
        select(Category)
        .where(Category.is_active.is_(True), Category.parent_id.is_(None))
        .order_by(Category.sort_order, Category.name)
    )
    return GigSearchResponse.build(
        items,
        total,
        filters,
        categories=[CategoryResponse.model_validate(c) for c in categories.scalars().all()],
    )


@router.get("/mine", response_model=GigListPage)
async def get_my_gigs(
    current_user: SellerUser,
    db: DbSession,
    params: Annotated[MyGigFilters, Query()],
) -> GigListPage:
    """The seller's own gigs in every status except deleted."""
    query = select(Gig).where(Gig.seller_id == current_user.id, Gig.status != GigStatus.DELETED)
    if params.status is not None:
        query = query.where(Gig.status == params.status)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.execute(
        query.options(*gig_list_options())
        .order_by(Gig.updated_at.desc(), Gig.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    )
    return GigListPage.build([gig_list_item(g) for g in result.scalars().all()], total, params)


@router.get("/{gig_id}", response_model=GigResponse)
async def get_gig(gig_id: int, db: DbSession, viewer: OptionalUser) -> Gig:
    # The owner and admins can preview gigs that are not published; nobody else can.
    gig = await db.get(Gig, gig_id)
    if gig is None or gig.status == GigStatus.DELETED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    if gig.status != GigStatus.ACTIVE:
        if viewer is None or (viewer.id != gig.seller_id and viewer.role != UserRole.ADMIN):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
        return await load_gig_detail(db, gig_id)
    if viewer is not None and viewer.id == gig.seller_id:
        return await load_gig_detail(db, gig_id)  # sellers do not inflate their own views

    # Count the view with an atomic UPDATE, then reload (populate_existing refreshes
    # views_count). A view is not an edit, so updated_at stays: it orders the seller's list.
    # Losing the last few views in a crash is fine, so this commit does not wait for the disk,
    # and the row lock is not held through a flush when many people open the same gig.
    await db.execute(text("SET LOCAL synchronous_commit TO OFF"))
    counted = await db.execute(
        update(Gig)
        .where(Gig.id == gig_id, Gig.status == GigStatus.ACTIVE)
        .values(views_count=Gig.views_count + 1, updated_at=Gig.updated_at)
        .returning(Gig.id)
    )
    if counted.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    await db.commit()
    return await load_gig_detail(db, gig_id)


@router.patch("/{gig_id}", response_model=GigResponse)
async def update_gig(gig_id: int, gig_data: GigUpdate, current_user: CurrentUser, db: DbSession) -> Gig:
    await _get_owned_gig(db, gig_id, current_user)
    gig = await load_gig_detail(db, gig_id)
    before = _moderated_content(gig)
    # An admin editing a seller's gig may keep the seller's own uploads.
    await require_own_media(db, gig.seller_id, [*(gig_data.images or []), gig_data.video_url])
    data = gig_data.model_dump(exclude_unset=True, exclude={"images", "faq", "packages"})
    if "category_id" in data:
        await _ensure_category(db, data["category_id"])
    for field, value in data.items():
        setattr(gig, field, value)
    if gig_data.faq is not None:
        gig.faq = [item.model_dump() for item in gig_data.faq]
    if gig_data.images is not None:
        await db.execute(delete(GigImage).where(GigImage.gig_id == gig.id))
        db.add_all(GigImage(gig_id=gig.id, url=url, sort_order=i) for i, url in enumerate(gig_data.images))
    if gig_data.packages is not None:
        await _replace_packages(db, gig, gig_data.packages)
    return await _save_edit(db, gig, before, current_user)


async def _replace_packages(db: DbSession, gig: Gig, packages: list[GigPackageCreate]) -> None:
    _require_distinct_types(packages)
    old = {package.type: package for package in gig.packages}
    for position, data in enumerate(packages):
        package = old.pop(data.type, None)
        if package is None:
            db.add(GigPackage(gig_id=gig.id, **data.model_dump(), sort_order=position))
            continue
        for field, value in data.model_dump().items():
            setattr(package, field, value)
        package.sort_order = position
    for package in old.values():
        await _remove_package(db, package)


async def _remove_package(db: DbSession, package: GigPackage) -> None:
    has_orders = (await db.execute(select(exists().where(Order.package_id == package.id)))).scalar()
    if has_orders:
        # Orders keep a reference to their package (ON DELETE RESTRICT): retire it instead.
        package.is_active = False
    else:
        await db.delete(package)


@router.patch("/{gig_id}/status", response_model=GigResponse)
async def update_gig_status(
    gig_id: int, status_data: GigStatusUpdate, current_user: CurrentUser, db: DbSession
) -> Gig:
    gig = await _get_owned_gig(db, gig_id, current_user)
    if gig.seller_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Moderators use the admin endpoints"
        )
    if status_data.status not in SELLER_GIG_TRANSITIONS.get(gig.status, frozenset()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change a {gig.status} gig to {status_data.status}",
        )
    if status_data.status == GigStatus.PENDING_REVIEW:
        gig.rejection_reason = None
    gig.status = status_data.status
    await db.commit()
    return await load_gig_detail(db, gig.id)


@router.delete("/{gig_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_gig(gig_id: int, current_user: CurrentUser, db: DbSession) -> None:
    gig = await _get_owned_gig(db, gig_id, current_user)
    gig.status = GigStatus.DELETED  # soft delete: orders and reviews keep pointing at it
    await db.commit()


@router.post("/{gig_id}/packages", response_model=GigPackageResponse, status_code=status.HTTP_201_CREATED)
async def add_gig_package(
    gig_id: int, package_data: GigPackageCreate, current_user: CurrentUser, db: DbSession
) -> GigPackage:
    await _get_owned_gig(db, gig_id, current_user)
    gig = await load_gig_detail(db, gig_id)
    before = _moderated_content(gig)
    existing = await db.execute(select(func.count(GigPackage.id)).where(GigPackage.gig_id == gig_id))
    count = existing.scalar_one()
    duplicate = await db.execute(
        select(GigPackage.id).where(GigPackage.gig_id == gig_id, GigPackage.type == package_data.type)
    )
    if duplicate.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Package type {package_data.type.value} already exists",
        )
    package = _package(package_data, sort_order=count)
    package.gig_id = gig_id
    db.add(package)
    await _save_edit(db, gig, before, current_user)
    return package


async def _get_owned_package(db: DbSession, gig_id: int, package_id: int, user: User) -> GigPackage:
    await _get_owned_gig(db, gig_id, user)
    result = await db.execute(
        select(GigPackage).where(GigPackage.id == package_id, GigPackage.gig_id == gig_id)
    )
    package = result.scalar_one_or_none()
    if package is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Package not found")
    return package


@router.patch("/{gig_id}/packages/{package_id}", response_model=GigPackageResponse)
async def update_gig_package(
    gig_id: int,
    package_id: int,
    package_data: GigPackageUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> GigPackage:
    package = await _get_owned_package(db, gig_id, package_id, current_user)
    gig = await load_gig_detail(db, gig_id)
    before = _moderated_content(gig)
    for field, value in package_data.model_dump(exclude_unset=True).items():
        setattr(package, field, value)
    await _save_edit(db, gig, before, current_user)
    return package


@router.delete("/{gig_id}/packages/{package_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_gig_package(gig_id: int, package_id: int, current_user: CurrentUser, db: DbSession) -> None:
    package = await _get_owned_package(db, gig_id, package_id, current_user)
    others = select(GigPackage.id).where(
        GigPackage.gig_id == gig_id, GigPackage.id != package_id, GigPackage.is_active.is_(True)
    )
    if await db.scalar(others.limit(1)) is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A gig needs at least one package")
    await _remove_package(db, package)
    await db.commit()

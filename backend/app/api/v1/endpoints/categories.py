from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.deps import AdminUser, DbSession
from app.application import audit
from app.domain.marketplace import Category, Gig
from app.schemas.gig import CategoryCreate, CategoryDetail, CategoryResponse, CategoryUpdate

router = APIRouter()


async def _get_category(db: DbSession, category_id: int) -> Category:
    category = await db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    return category


async def _flush_or_conflict(db: DbSession) -> None:
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this slug already exists, or the parent does not exist",
        ) from None


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(category_data: CategoryCreate, current_user: AdminUser, db: DbSession) -> Category:
    category = Category(**category_data.model_dump(exclude_none=True))
    db.add(category)
    await _flush_or_conflict(db)
    audit.record(db, current_user, "category.create", "category", category.id, name=category.name)
    await db.commit()
    return category


@router.get("", response_model=list[CategoryResponse])
async def get_categories(db: DbSession, parent_id: Annotated[int | None, Query()] = None) -> list[Category]:
    query = select(Category).where(Category.is_active.is_(True))
    if parent_id is not None:
        query = query.where(Category.parent_id == parent_id)
    else:
        query = query.where(Category.parent_id.is_(None))
    result = await db.execute(query.order_by(Category.sort_order, Category.name))
    return list(result.scalars().all())


@router.get("/{category_id}", response_model=CategoryDetail)
async def get_category(category_id: int, db: DbSession) -> Category:
    result = await db.execute(
        select(Category).options(selectinload(Category.children)).where(Category.id == category_id)
    )
    category = result.scalar_one_or_none()
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    return category


@router.patch("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: int, category_data: CategoryUpdate, current_user: AdminUser, db: DbSession
) -> Category:
    category = await _get_category(db, category_id)
    changes = category_data.model_dump(exclude_unset=True)
    if category_data.translations is not None:
        changes["translations"] = category_data.translations.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(category, field, value)
    await _flush_or_conflict(db)
    audit.record(db, current_user, "category.update", "category", category.id, changes=changes)
    await db.commit()
    return category


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(category_id: int, current_user: AdminUser, db: DbSession) -> None:
    category = await _get_category(db, category_id)
    has_gigs = (await db.execute(select(exists().where(Gig.category_id == category_id)))).scalar()
    if has_gigs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category still has gigs; move them or deactivate the category instead",
        )
    await db.delete(category)
    audit.record(db, current_user, "category.delete", "category", category.id, name=category.name)
    await db.commit()

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import CurrentUser, DbSession
from app.api.v1.serializers import gig_list_item, gig_list_options
from app.domain.marketplace import Favorite, Gig, GigStatus
from app.schemas.common import PageParams
from app.schemas.gig import GigListPage

router = APIRouter()


@router.get("", response_model=GigListPage)
async def list_favorites(
    current_user: CurrentUser, db: DbSession, params: Annotated[PageParams, Query()]
) -> GigListPage:
    """Saved gigs that are still published, most recently saved first."""
    query = (
        select(Gig)
        .join(Favorite, Favorite.gig_id == Gig.id)
        .where(Favorite.user_id == current_user.id, Gig.status == GigStatus.ACTIVE)
    )
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    result = await db.execute(
        query.options(*gig_list_options())
        .order_by(Favorite.created_at.desc(), Favorite.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    )
    return GigListPage.build([gig_list_item(g) for g in result.scalars().all()], total, params)


@router.put("/{gig_id}", status_code=status.HTTP_204_NO_CONTENT)
async def add_favorite(gig_id: int, current_user: CurrentUser, db: DbSession) -> None:
    """Idempotent: saving a gig twice is not an error."""
    gig = await db.get(Gig, gig_id)
    if gig is None or gig.status != GigStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found")
    await db.execute(
        insert(Favorite)
        .values(user_id=current_user.id, gig_id=gig_id)
        .on_conflict_do_nothing(constraint="uq_favorite_user_gig")
    )
    await db.commit()


@router.delete("/{gig_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_favorite(gig_id: int, current_user: CurrentUser, db: DbSession) -> None:
    await db.execute(delete(Favorite).where(Favorite.user_id == current_user.id, Favorite.gig_id == gig_id))
    await db.commit()

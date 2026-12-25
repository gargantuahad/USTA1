"""Builders for list items that combine several loaded objects, shared by the routers."""

from sqlalchemy.orm import selectinload
from sqlalchemy.orm.strategy_options import _AbstractLoad

from app.domain.marketplace import Gig, Review
from app.domain.user import User
from app.schemas.gig import GigListItem
from app.schemas.review import ReviewListItem
from app.schemas.user import PUBLIC_NAME_FALLBACK, UserPublic


def gig_list_options() -> list[_AbstractLoad]:
    """Loader options required by `gig_list_item`."""
    return [
        selectinload(Gig.seller).selectinload(User.profile),
        selectinload(Gig.packages),
        selectinload(Gig.images),
    ]


def gig_list_item(gig: Gig) -> GigListItem:
    active_packages = [p for p in gig.packages if p.is_active]
    cheapest = min(active_packages, key=lambda p: p.price) if active_packages else None
    return GigListItem(
        id=gig.id,
        title=gig.title,
        short_description=gig.short_description,
        seller_id=gig.seller_id,
        category_id=gig.category_id,
        status=gig.status,
        rating=gig.rating,
        review_count=gig.review_count,
        views_count=gig.views_count,
        min_price=cheapest.price if cheapest else None,
        currency=cheapest.currency if cheapest else None,
        delivery_time_days=gig.delivery_time_days,
        tags=gig.tags,
        main_image=gig.images[0].url if gig.images else None,
        rejection_reason=gig.rejection_reason,
        seller=UserPublic.model_validate(gig.seller),
        created_at=gig.created_at,
    )


def display_name(user: User) -> str:
    """Public name of a user whose `profile` is loaded. Never falls back to the email."""
    return user.profile.full_name if user.profile else PUBLIC_NAME_FALLBACK


def review_list_item(review: Review) -> ReviewListItem:
    """Needs `review.reviewer.profile` loaded."""
    reviewer = review.reviewer
    return ReviewListItem(
        id=review.id,
        order_id=review.order_id,
        gig_id=review.gig_id,
        reviewer_id=review.reviewer_id,
        rating=review.rating,
        comment=review.comment,
        seller_response=review.seller_response,
        created_at=review.created_at,
        reviewer_name=display_name(reviewer),
        reviewer_avatar=reviewer.profile.avatar_url if reviewer.profile else None,
    )

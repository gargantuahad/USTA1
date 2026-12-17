from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Page


class ReviewCreate(BaseModel):
    order_id: int
    rating: int = Field(..., ge=1, le=5)
    comment: str | None = Field(None, max_length=5000)


class ReviewUpdate(BaseModel):
    rating: int | None = Field(None, ge=1, le=5)
    comment: str | None = Field(None, max_length=5000)


class ReviewReply(BaseModel):
    response: str = Field(..., min_length=1, max_length=5000)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    gig_id: int
    reviewer_id: int
    seller_id: int
    rating: int
    comment: str | None = None
    is_public: bool
    seller_response: str | None = None
    seller_responded_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReviewListItem(BaseModel):
    id: int
    order_id: int
    gig_id: int
    reviewer_id: int
    rating: int
    comment: str | None = None
    seller_response: str | None = None
    created_at: datetime
    reviewer_name: str
    reviewer_avatar: str | None = None


class ReviewPage(Page[ReviewListItem]):
    pass


class ReviewStats(BaseModel):
    average_rating: float
    total_reviews: int
    rating_distribution: dict[int, int]  # {1: count, ..., 5: count}

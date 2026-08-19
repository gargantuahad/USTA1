from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class ReviewBase(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=5000)


class ReviewCreate(ReviewBase):
    order_id: int


class ReviewUpdate(BaseModel):
    rating: Optional[int] = Field(None, ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=5000)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    order_id: int
    gig_id: int
    reviewer_id: int
    seller_id: int
    rating: int
    comment: Optional[str] = None
    is_public: bool
    seller_response: Optional[str] = None
    seller_responded_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    reviewer: Optional["UserResponse"] = None


class ReviewListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    order_id: int
    gig_id: int
    reviewer_id: int
    rating: int
    comment: Optional[str] = None
    created_at: datetime
    reviewer_name: str
    reviewer_avatar: Optional[str] = None


class ReviewStats(BaseModel):
    average_rating: float
    total_reviews: int
    rating_distribution: dict[int, int]  # {1: count, 2: count, ...}
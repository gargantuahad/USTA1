from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.marketplace import EscrowStatus, GigStatus, OrderStatus
from app.schemas.common import MediaUrl, Page, PageParams
from app.schemas.gig import GigPackageResponse
from app.schemas.user import UserPublic


class OrderCreate(BaseModel):
    gig_id: int
    package_id: int
    requirements: str | None = Field(None, max_length=5000)


class OrderUpdate(BaseModel):
    """The buyer may change the requirements until the seller delivers. Status changes go
    through the action endpoints (deliver, approve, cancel, ...), never through PATCH."""

    model_config = ConfigDict(extra="forbid")

    requirements: str = Field(..., max_length=5000)


class OrderDeliveryRequest(BaseModel):
    delivery_message: str = Field(..., min_length=1, max_length=5000)
    attachments: list[MediaUrl] = Field(default=[], max_length=10)


class OrderRevisionRequest(BaseModel):
    revision_message: str = Field(..., min_length=1, max_length=5000)
    attachments: list[MediaUrl] = Field(default=[], max_length=10)


class OrderCancellationRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)


class OrderDisputeRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000)


class GigSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: GigStatus


class OrderResponse(BaseModel):
    """Load gig, package, buyer.profile and seller.profile before validating."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    gig_id: int
    buyer_id: int
    seller_id: int
    package_id: int
    status: OrderStatus
    escrow_status: EscrowStatus
    amount: int
    currency: str
    platform_fee: int
    seller_amount: int
    requirements: str | None = None
    delivery_deadline: datetime | None = None
    delivered_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    revision_count: int
    max_revisions: int
    created_at: datetime
    updated_at: datetime
    gig: GigSummary
    package: GigPackageResponse
    buyer: UserPublic
    seller: UserPublic


class OrderListItem(BaseModel):
    id: int
    gig_id: int
    buyer_id: int
    seller_id: int
    status: OrderStatus
    escrow_status: EscrowStatus
    amount: int
    currency: str
    delivery_deadline: datetime | None = None
    created_at: datetime
    gig_title: str
    gig_image: str | None = None
    buyer_name: str
    seller_name: str


class OrderSearchFilters(PageParams):
    status: OrderStatus | None = None
    role: Literal["buyer", "seller"] | None = None


class OrderSearchResponse(Page[OrderListItem]):
    pass

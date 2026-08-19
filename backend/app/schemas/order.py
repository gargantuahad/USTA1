from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class OrderStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    DELIVERED = "delivered"
    REVISION = "revision"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    DISPUTED = "disputed"


class EscrowStatus(str, Enum):
    HELD = "held"
    RELEASED = "released"
    REFUNDED = "refunded"
    PARTIAL_REFUND = "partial_refund"


class OrderBase(BaseModel):
    gig_id: int
    package_id: int
    requirements: Optional[str] = None


class OrderCreate(OrderBase):
    pass


class OrderUpdate(BaseModel):
    status: Optional[OrderStatus] = None
    requirements: Optional[str] = None


class OrderDeliveryRequest(BaseModel):
    delivery_message: str = Field(..., min_length=1, max_length=5000)
    attachments: List[str] = []


class OrderRevisionRequest(BaseModel):
    revision_message: str = Field(..., min_length=1, max_length=5000)
    attachments: List[str] = []


class OrderCompletionRequest(BaseModel):
    pass


class OrderCancellationRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)


class OrderDisputeRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000)


class OrderResponse(BaseModel):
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
    requirements: Optional[str] = None
    delivery_deadline: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None
    revision_count: int
    max_revisions: int
    created_at: datetime
    updated_at: datetime
    
    # Related objects
    gig: Optional["GigListItem"] = None
    package: Optional["GigPackageResponse"] = None
    buyer: Optional["UserResponse"] = None
    seller: Optional["UserResponse"] = None


OrderResponse.model_rebuild()


class OrderListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    gig_id: int
    buyer_id: int
    seller_id: int
    status: OrderStatus
    escrow_status: EscrowStatus
    amount: int
    currency: str
    delivery_deadline: Optional[datetime] = None
    created_at: datetime
    gig_title: str
    gig_image: Optional[str] = None
    buyer_name: str
    seller_name: str


class OrderSearchFilters(BaseModel):
    status: Optional[OrderStatus] = None
    role: Optional[str] = None  # buyer or seller
    page: int = 1
    limit: int = 20


class OrderSearchResponse(BaseModel):
    items: List[OrderListItem]
    total: int
    page: int
    limit: int
    total_pages: int
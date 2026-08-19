from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class GigStatus(str, Enum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    ACTIVE = "active"
    PAUSED = "paused"
    REJECTED = "rejected"
    DELETED = "deleted"


class PackageType(str, Enum):
    BASIC = "basic"
    STANDARD = "standard"
    PREMIUM = "premium"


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


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=100)
    parent_id: Optional[int] = None
    icon: Optional[str] = None
    sort_order: int = 0


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    slug: Optional[str] = Field(None, min_length=1, max_length=100)
    parent_id: Optional[int] = None
    icon: Optional[str] = None
    sort_order: Optional[int] = None


class CategoryResponse(CategoryBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    children: List["CategoryResponse"] = []


CategoryResponse.model_rebuild()


class GigPackageBase(BaseModel):
    package_type: PackageType
    title: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=2000)
    price: int = Field(..., ge=0)  # Price in smallest currency unit (tiyn for KZT)
    currency: str = Field(default="KZT", min_length=3, max_length=3)
    delivery_days: int = Field(..., ge=1, le=365)
    revisions: int = Field(default=0, ge=0, le=10)
    features: List[str] = []


class GigPackageCreate(GigPackageBase):
    pass


class GigPackageUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, min_length=1, max_length=2000)
    price: Optional[int] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    delivery_days: Optional[int] = Field(None, ge=1, le=365)
    revisions: Optional[int] = Field(None, ge=0, le=10)
    features: Optional[List[str]] = None


class GigPackageResponse(GigPackageBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    gig_id: int
    created_at: datetime
    updated_at: datetime


class GigImageBase(BaseModel):
    url: str
    sort_order: int = 0


class GigImageCreate(GigImageBase):
    pass


class GigImageResponse(GigImageBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    gig_id: int


class GigFAQBase(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    answer: str = Field(..., min_length=1, max_length=2000)
    sort_order: int = 0


class GigFAQCreate(GigFAQBase):
    pass


class GigFAQResponse(GigFAQBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    gig_id: int


class GigRequirementBase(BaseModel):
    description: str = Field(..., min_length=1, max_length=500)
    is_required: bool = True
    sort_order: int = 0


class GigRequirementCreate(GigRequirementBase):
    pass


class GigRequirementResponse(GigRequirementBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    gig_id: int


class GigBase(BaseModel):
    title: str = Field(..., min_length=5, max_length=120)
    description: str = Field(..., min_length=50, max_length=10000)
    category_id: int
    tags: List[str] = []
    delivery_days: int = Field(..., ge=1, le=365)


class GigCreate(GigBase):
    packages: List[GigPackageCreate] = Field(..., min_length=1, max_length=3)
    images: List[GigImageCreate] = Field(default=[], max_length=8)
    faqs: List[GigFAQCreate] = []
    requirements: List[GigRequirementCreate] = []


class GigUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=5, max_length=120)
    description: Optional[str] = Field(None, min_length=50, max_length=10000)
    category_id: Optional[int] = None
    tags: Optional[List[str]] = None
    delivery_days: Optional[int] = Field(None, ge=1, le=365)
    status: Optional[GigStatus] = None


class GigResponse(GigBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    seller_id: int
    status: GigStatus
    rating: float
    review_count: int
    view_count: int
    order_count: int
    created_at: datetime
    updated_at: datetime
    packages: List[GigPackageResponse] = []
    images: List[GigImageResponse] = []
    faqs: List[GigFAQResponse] = []
    requirements: List[GigRequirementResponse] = []
    seller: Optional["UserResponse"] = None
    category: Optional[CategoryResponse] = None


GigResponse.model_rebuild()


class GigListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    title: str
    description: str
    seller_id: int
    category_id: int
    status: GigStatus
    rating: float
    review_count: int
    view_count: int
    min_price: int
    currency: str
    delivery_days: int
    tags: List[str]
    main_image: Optional[str] = None
    seller_name: Optional[str] = None
    seller_avatar: Optional[str] = None
    seller_level: int
    created_at: datetime


class GigSearchFilters(BaseModel):
    query: Optional[str] = None
    category_id: Optional[int] = None
    subcategory_id: Optional[int] = None
    min_price: Optional[int] = None
    max_price: Optional[int] = None
    delivery_days: Optional[int] = None
    seller_level: Optional[int] = None
    min_rating: Optional[float] = None
    tags: Optional[List[str]] = None
    seller_country: Optional[str] = None
    language: Optional[str] = None
    sort_by: str = "relevance"  # relevance, price_asc, price_desc, rating, newest, delivery_time
    page: int = 1
    limit: int = 20


class GigSearchResponse(BaseModel):
    items: List[GigListItem]
    total: int
    page: int
    limit: int
    total_pages: int
    filters: GigSearchFilters
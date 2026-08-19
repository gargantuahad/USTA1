from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from app.domain.gig import GigStatus, PackageType, OrderStatus, EscrowStatus


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    icon: Optional[str] = None
    parent_id: Optional[int] = None
    sort_order: int = 0
    is_active: bool = True


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    slug: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    icon: Optional[str] = None
    parent_id: Optional[int] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


class CategoryResponse(CategoryBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    created_at: datetime
    updated_at: datetime
    children: List["CategoryResponse"] = []


CategoryResponse.model_rebuild()


class GigPackageBase(BaseModel):
    type: PackageType
    title: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1)
    price: int = Field(..., ge=0)
    currency: str = Field(default="KZT", min_length=3, max_length=3)
    delivery_time_days: int = Field(..., ge=1, le=365)
    revisions: int = Field(default=0, ge=0, le=100)
    features: List[str] = []
    is_active: bool = True
    sort_order: int = 0


class GigPackageCreate(GigPackageBase):
    pass


class GigPackageUpdate(BaseModel):
    type: Optional[PackageType] = None
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    price: Optional[int] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    delivery_time_days: Optional[int] = Field(None, ge=1, le=365)
    revisions: Optional[int] = Field(None, ge=0, le=100)
    features: Optional[List[str]] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class GigPackageResponse(GigPackageBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    gig_id: int
    created_at: datetime
    updated_at: datetime


class GigBase(BaseModel):
    category_id: int
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=50)
    short_description: Optional[str] = Field(None, max_length=500)
    delivery_time_days: int = Field(..., ge=1, le=365)
    tags: List[str] = []
    requirements: Optional[str] = None
    faq: List[dict] = []
    gallery_images: List[str] = []
    video_url: Optional[HttpUrl] = None


class GigCreate(GigBase):
    packages: List[GigPackageCreate] = Field(..., min_length=1, max_length=3)


class GigUpdate(BaseModel):
    category_id: Optional[int] = None
    title: Optional[str] = Field(None, min_length=5, max_length=200)
    description: Optional[str] = Field(None, min_length=50)
    short_description: Optional[str] = Field(None, max_length=500)
    delivery_time_days: Optional[int] = Field(None, ge=1, le=365)
    tags: Optional[List[str]] = None
    requirements: Optional[str] = None
    faq: Optional[List[dict]] = None
    gallery_images: Optional[List[str]] = None
    video_url: Optional[HttpUrl] = None
    status: Optional[GigStatus] = None


class GigPackageListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    type: PackageType
    title: str
    description: str
    price: int
    currency: str
    delivery_time_days: int
    revisions: int
    features: List[str]
    is_active: bool


class GigListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    seller_id: int
    category_id: int
    title: str
    short_description: Optional[str] = None
    status: GigStatus
    delivery_time_days: int
    rating: float
    review_count: int
    views_count: int
    orders_count: int
    tags: List[str]
    gallery_images: List[str]
    video_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    # Related
    category: Optional[CategoryResponse] = None
    seller: Optional["UserResponse"] = None
    packages: List[GigPackageListItem] = []


class GigDetail(GigListItem):
    description: str
    requirements: Optional[str] = None
    faq: List[dict] = []
    packages: List[GigPackageResponse] = []


class GigSearchFilters(BaseModel):
    query: Optional[str] = None
    category_id: Optional[int] = None
    min_price: Optional[int] = None
    max_price: Optional[int] = None
    delivery_time_max: Optional[int] = None
    seller_level: Optional[int] = None
    min_rating: Optional[float] = None
    tags: Optional[List[str]] = None
    status: GigStatus = GigStatus.ACTIVE
    sort_by: str = "relevance"  # relevance, price_asc, price_desc, rating, newest, delivery_time
    page: int = 1
    limit: int = 20


class GigSearchResponse(BaseModel):
    items: List[GigListItem]
    total: int
    page: int
    limit: int
    total_pages: int
    categories: List[CategoryResponse] = []


class GigStatusUpdate(BaseModel):
    status: GigStatus
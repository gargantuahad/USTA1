from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.config import settings
from app.domain.marketplace import GigStatus, PackageType
from app.schemas.common import MediaUrl, Page, PageParams, Tag
from app.schemas.user import UserPublic


def _platform_currency(value: str) -> str:
    """Prices are in the platform's currency only: payments and payouts run in one currency."""
    if value != settings.CURRENCY:
        raise ValueError(f"Prices must be in {settings.CURRENCY}")
    return value


Currency = Annotated[str, AfterValidator(_platform_currency)]

# --- Categories ---------------------------------------------------------------------------------


class CategoryTranslations(BaseModel):
    """The category's name in the other languages of the site; `name` is the Russian one."""

    ky: str | None = Field(None, min_length=1, max_length=100)
    en: str | None = Field(None, min_length=1, max_length=100)


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    translations: CategoryTranslations = CategoryTranslations()
    slug: str = Field(..., min_length=1, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(None, max_length=2000)
    icon: str | None = Field(None, max_length=100)
    parent_id: int | None = None
    sort_order: int = 0
    is_active: bool = True


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    translations: CategoryTranslations | None = None
    slug: str | None = Field(None, min_length=1, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(None, max_length=2000)
    icon: str | None = Field(None, max_length=100)
    parent_id: int | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class CategoryResponse(CategoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class CategoryDetail(CategoryResponse):
    """A category with its direct children. Load `Category.children` before validating."""

    children: list[CategoryResponse] = []


# --- Packages -----------------------------------------------------------------------------------


class GigPackageCreate(BaseModel):
    type: PackageType
    title: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=2000)
    price: int = Field(..., ge=0, description="In the smallest currency unit (tyiyn for KGS)")
    currency: Currency = settings.CURRENCY
    delivery_time_days: int = Field(..., ge=1, le=365)
    revisions: int = Field(default=0, ge=0, le=100)
    features: list[str] = Field(default=[], max_length=20)
    is_active: bool = True


class GigPackageUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, min_length=1, max_length=2000)
    price: int | None = Field(None, ge=0)
    currency: Currency | None = None
    delivery_time_days: int | None = Field(None, ge=1, le=365)
    revisions: int | None = Field(None, ge=0, le=100)
    features: list[str] | None = Field(None, max_length=20)
    is_active: bool | None = None


class GigPackageResponse(GigPackageCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gig_id: int
    sort_order: int
    created_at: datetime
    updated_at: datetime


# --- Gigs ---------------------------------------------------------------------------------------


class GigFAQItem(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    answer: str = Field(..., min_length=1, max_length=2000)


class GigImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    sort_order: int


class GigCreate(BaseModel):
    category_id: int
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=50, max_length=10000)
    short_description: str | None = Field(None, max_length=500)
    delivery_time_days: int = Field(..., ge=1, le=365)
    tags: list[Tag] = Field(default=[], max_length=10)
    requirements: str | None = Field(None, max_length=5000)
    faq: list[GigFAQItem] = Field(default=[], max_length=20)
    video_url: MediaUrl | None = None
    packages: list[GigPackageCreate] = Field(..., min_length=1, max_length=3)
    images: list[MediaUrl] = Field(default=[], max_length=8, description="Image URLs, in display order")


class GigUpdate(BaseModel):
    category_id: int | None = None
    title: str | None = Field(None, min_length=5, max_length=200)
    description: str | None = Field(None, min_length=50, max_length=10000)
    short_description: str | None = Field(None, max_length=500)
    delivery_time_days: int | None = Field(None, ge=1, le=365)
    tags: list[Tag] | None = Field(None, max_length=10)
    requirements: str | None = Field(None, max_length=5000)
    faq: list[GigFAQItem] | None = Field(None, max_length=20)
    video_url: MediaUrl | None = None
    images: list[MediaUrl] | None = Field(None, max_length=8, description="Replaces all images")
    packages: list[GigPackageCreate] | None = Field(
        None, min_length=1, max_length=3, description="Replaces all packages, matched by type"
    )


class GigStatusUpdate(BaseModel):
    """What a seller may request: submit for review (pending_review), withdraw (draft),
    pause, or resume (active, only from paused). Approval and rejection are admin actions."""

    status: GigStatus


class MyGigFilters(PageParams):
    status: GigStatus | None = None


class GigRejection(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000)


class GigResponse(BaseModel):
    """A gig with everything needed for its page.

    Load packages, images, category and seller.profile before validating.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    seller_id: int
    category_id: int
    title: str
    description: str
    short_description: str | None = None
    status: GigStatus
    delivery_time_days: int
    rating: float
    review_count: int
    views_count: int
    orders_count: int
    tags: list[str]
    requirements: str | None = None
    faq: list[GigFAQItem]
    video_url: str | None = None
    rejection_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    packages: list[GigPackageResponse]
    images: list[GigImageResponse]
    category: CategoryResponse
    seller: UserPublic


class GigListItem(BaseModel):
    id: int
    title: str
    short_description: str | None = None
    seller_id: int
    category_id: int
    status: GigStatus
    rating: float
    review_count: int
    views_count: int
    min_price: int | None = None
    currency: str | None = None
    delivery_time_days: int
    tags: list[str]
    main_image: str | None = None
    rejection_reason: str | None = Field(None, description="On rejected gigs, for their seller")
    seller: UserPublic
    created_at: datetime


class GigSearchFilters(PageParams):
    query: str | None = Field(None, max_length=100)
    category_id: int | None = None
    min_price: int | None = Field(None, ge=0)
    max_price: int | None = Field(None, ge=0)
    delivery_days: int | None = Field(None, ge=1, description="Maximum delivery time in days")
    seller_level: int | None = Field(None, ge=0)
    min_rating: float | None = Field(None, ge=0, le=5)
    tags: list[Tag] | None = Field(None, max_length=10)
    sort_by: Literal["relevance", "price_asc", "price_desc", "rating", "newest", "delivery_time"] = (
        "relevance"
    )


class GigListPage(Page[GigListItem]):
    pass


class GigSearchResponse(Page[GigListItem]):
    categories: list[CategoryResponse] = Field(default_factory=list)

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.marketplace import DisputeOutcome, DisputeStatus
from app.domain.user import UserRole, UserStatus
from app.schemas.common import Page, PageParams
from app.schemas.order import OrderResponse
from app.schemas.user import UserWithProfile


class DisputeResponse(BaseModel):
    """Load order (with order_load_options) before validating."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    initiator_id: int
    reason: str
    status: DisputeStatus
    outcome: DisputeOutcome | None = None
    refund_amount: int | None = None
    resolution: str | None = None
    resolved_by: int | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    order: OrderResponse


class DisputeFilters(PageParams):
    status: DisputeStatus | None = DisputeStatus.OPEN


class DisputePage(Page[DisputeResponse]):
    pass


class DisputeResolution(BaseModel):
    outcome: DisputeOutcome
    resolution: str = Field(..., min_length=1, max_length=2000, description="Shown to both parties")
    refund_amount: int | None = Field(
        None, gt=0, description="Required for 'partial': the amount returned to the buyer"
    )


class UserFilters(PageParams):
    query: str | None = Field(None, max_length=255, description="Matches email or name")
    role: UserRole | None = None
    status: UserStatus | None = None


class AdminUserPage(Page[UserWithProfile]):
    pass


class SuspendRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)


class GigModerationFilters(PageParams):
    sort: Literal["oldest", "newest"] = "oldest"

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.operations import ReportReason, ReportStatus, ReportTarget
from app.schemas.common import Page, PageParams


class SiteInfo(BaseModel):
    """What the site needs to know about this deployment before anyone signs in."""

    currency: str
    test_payments: bool = Field(description="Payments are simulated: no money moves")
    email_verification: bool = Field(description="New accounts must confirm their email address")
    email_enabled: bool = Field(description="Emails are sent, so a forgotten password can be reset")


class ClientError(BaseModel):
    """An error in the visitor's browser. No personal data: the path only, without its query."""

    message: str = Field(..., min_length=1, max_length=1000)
    path: str = Field(..., min_length=1, max_length=500)


class ReportCreate(BaseModel):
    target_type: ReportTarget
    target_id: int
    reason: ReportReason
    comment: str | None = Field(None, max_length=2000)


class ReportCreated(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: ReportStatus


class ReportResponse(ReportCreated):
    target_type: ReportTarget
    target_id: int
    subject_id: int
    order_id: int | None = None
    excerpt: str
    reason: ReportReason
    comment: str | None = None
    resolution: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    reporter_name: str
    subject_name: str


class ReportFilters(PageParams):
    status: ReportStatus | None = ReportStatus.OPEN


class ReportPage(Page[ReportResponse]):
    pass


class ReportResolution(BaseModel):
    status: Literal[ReportStatus.RESOLVED, ReportStatus.DISMISSED]
    resolution: str = Field(..., min_length=1, max_length=2000, description="A note for other admins")


class AuditEntry(BaseModel):
    id: int
    admin_name: str
    action: str
    target_type: str
    target_id: int
    details: dict[str, Any]
    created_at: datetime


class AuditPage(Page[AuditEntry]):
    pass


class ErrorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    message: str
    location: str
    count: int
    first_seen_at: datetime
    last_seen_at: datetime
    release: str
    request_id: str | None = None


class ErrorPage(Page[ErrorResponse]):
    pass


class JobStatus(BaseModel):
    name: str
    every_seconds: int
    started_at: datetime | None = None
    ok: bool | None = None
    result: int | None = None
    error: str | None = None
    late: bool = Field(description="Has not started for much longer than its interval")


class Overview(BaseModel):
    """The state of the marketplace and of the platform behind it, on one page."""

    release: str
    currency: str
    # Marketplace
    buyers: int
    sellers: int
    new_users_7d: int
    published_gigs: int
    orders_by_status: dict[str, int]
    orders_7d: int
    completed_amount: int = Field(description="Total of completed orders")
    platform_revenue: int
    # Waiting for a person
    gigs_to_review: int
    open_disputes: int
    open_reports: int
    failed_refunds: int
    failed_payouts: int
    # Technical
    refunds_waiting: int
    payouts_waiting: int
    failed_payment_events_7d: int
    errors_24h: int
    jobs: list[JobStatus]

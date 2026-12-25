"""Records the platform keeps about its own running: background jobs, shared rate-limit counters,
errors, what admins did, and what users reported."""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import BaseModel
from app.db.session import Base
from app.domain.user import User


class RateLimitWindow(Base):
    """One counter of the "postgres" rate limiter. Expired rows are deleted by the clean_up job."""

    __tablename__ = "rate_limit_windows"

    bucket: Mapped[str] = mapped_column(String(300), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class JobRun(Base):
    """The latest run of each background job. `started_at` also claims the run: whoever moves it
    forward runs the job, so several workers or API instances never run the same one twice."""

    __tablename__ = "job_runs"

    name: Mapped[str] = mapped_column(String(100), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    result: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ErrorEvent(Base):
    """One kind of error, counted. No request bodies, query strings or user data."""

    __tablename__ = "error_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # api, browser or csp
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    location: Mapped[str] = mapped_column(String(300), nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    release: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)


class AdminAction(BaseModel):
    """The audit log: every change an admin makes. Rows are only ever added."""

    __tablename__ = "admin_actions"

    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    admin: Mapped[User] = relationship(lazy="raise")

    __table_args__ = (
        Index("ix_admin_actions_created_at", "created_at"),
        Index("ix_admin_actions_target", "target_type", "target_id"),
    )


class ReportTarget(enum.StrEnum):
    GIG = "gig"
    USER = "user"
    MESSAGE = "message"


class ReportReason(enum.StrEnum):
    FRAUD = "fraud"
    PROHIBITED = "prohibited"  # illegal or not allowed on the platform
    OFFENSIVE = "offensive"
    COPIED = "copied"  # someone else's work
    OFF_PLATFORM = "off_platform"  # asks to pay or talk outside the platform
    OTHER = "other"


class ReportStatus(enum.StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"  # action was taken
    DISMISSED = "dismissed"


class Report(BaseModel):
    """A user's complaint. `excerpt` is what they saw at the time: the gig or message may be edited
    or deleted before an admin looks."""

    __tablename__ = "reports"

    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_type: Mapped[ReportTarget] = mapped_column(Enum(ReportTarget), nullable=False)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Who is responsible for the reported thing.
    subject_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    order_id: Mapped[int | None] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=True
    )  # for messages
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[ReportReason] = mapped_column(Enum(ReportReason), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus), default=ReportStatus.OPEN, nullable=False
    )
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reporter: Mapped[User] = relationship(foreign_keys=[reporter_id], lazy="raise")
    subject: Mapped[User] = relationship(foreign_keys=[subject_id], lazy="raise")

    __table_args__ = (
        Index("ix_reports_status", "status"),
        Index("ix_reports_subject_id", "subject_id"),
        # One open report per person and thing; they may report it again once it is closed.
        Index(
            "uq_reports_open",
            "reporter_id",
            "target_type",
            "target_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
    )

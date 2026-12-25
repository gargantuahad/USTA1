from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import BaseModel
from app.domain.user import User


class GigStatus(enum.StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    ACTIVE = "active"
    PAUSED = "paused"
    REJECTED = "rejected"
    DELETED = "deleted"


class PackageType(enum.StrEnum):
    BASIC = "basic"
    STANDARD = "standard"
    PREMIUM = "premium"


class OrderStatus(enum.StrEnum):
    PENDING_PAYMENT = "pending_payment"
    ACTIVE = "active"
    DELIVERED = "delivered"
    REVISION = "revision"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    DISPUTED = "disputed"


class DisputeStatus(enum.StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


class DisputeOutcome(enum.StrEnum):
    REFUND = "refund"  # full refund to the buyer, order cancelled
    RELEASE = "release"  # seller is paid, order completed
    PARTIAL = "partial"  # buyer gets refund_amount back, the seller is paid the rest


class EscrowStatus(enum.StrEnum):
    NONE = "none"  # not paid yet
    HELD = "held"
    RELEASED = "released"
    REFUNDED = "refunded"
    PARTIAL_REFUND = "partial_refund"


# Every relationship is lazy="raise": load what you need explicitly (selectinload/joinedload).
# Implicit lazy loading does not work with AsyncSession and fails at runtime.


class Category(BaseModel):
    __tablename__ = "categories"

    # In Russian. `translations` holds the other languages, {"ky": ..., "en": ...}; a page in a
    # language without one shows `name`.
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    translations: Mapped[dict[str, str]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon: Mapped[str | None] = mapped_column(String(100), nullable=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    parent: Mapped[Category | None] = relationship(
        back_populates="children", remote_side="Category.id", lazy="raise"
    )
    children: Mapped[list[Category]] = relationship(back_populates="parent", lazy="raise")
    gigs: Mapped[list[Gig]] = relationship(back_populates="category", lazy="raise")

    __table_args__ = (Index("ix_categories_parent_id", "parent_id"),)


class Gig(BaseModel):
    __tablename__ = "gigs"

    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    short_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[GigStatus] = mapped_column(Enum(GigStatus), default=GigStatus.DRAFT, nullable=False)
    delivery_time_days: Mapped[int] = mapped_column(Integer, nullable=False)  # base delivery time
    rating: Mapped[float] = mapped_column(default=0.0, nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    views_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    orders_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    # List of {"question": str, "answer": str}
    faq: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    video_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Set by a moderator when status becomes REJECTED; cleared when resubmitted.
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    seller: Mapped[User] = relationship(back_populates="gigs", foreign_keys=[seller_id], lazy="raise")
    category: Mapped[Category] = relationship(back_populates="gigs", lazy="raise")
    packages: Mapped[list[GigPackage]] = relationship(
        back_populates="gig",
        cascade="all, delete-orphan",
        order_by="GigPackage.sort_order",
        lazy="raise",
    )
    images: Mapped[list[GigImage]] = relationship(
        back_populates="gig",
        cascade="all, delete-orphan",
        order_by="GigImage.sort_order",
        lazy="raise",
    )
    orders: Mapped[list[Order]] = relationship(back_populates="gig", lazy="raise")
    reviews: Mapped[list[Review]] = relationship(back_populates="gig", lazy="raise")
    favorites: Mapped[list[Favorite]] = relationship(
        back_populates="gig", cascade="all, delete-orphan", lazy="raise"
    )

    __table_args__ = (
        Index("ix_gigs_seller_id", "seller_id"),
        Index("ix_gigs_category_id", "category_id"),
        Index("ix_gigs_status", "status"),
        Index("ix_gigs_rating", "rating"),
        Index("ix_gigs_tags", "tags", postgresql_using="gin"),
        # Search runs ILIKE '%word%' on title and description: trigram indexes (pg_trgm) answer
        # that without reading every gig. Cyrillic needs a UTF-8 database locale, not "C".
        Index(
            "ix_gigs_title_trgm", "title", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"}
        ),
        Index(
            "ix_gigs_description_trgm",
            "description",
            postgresql_using="gin",
            postgresql_ops={"description": "gin_trgm_ops"},
        ),
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_gigs_rating_range"),
        CheckConstraint("delivery_time_days > 0", name="ck_gigs_delivery_positive"),
    )


class GigImage(BaseModel):
    __tablename__ = "gig_images"

    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    gig: Mapped[Gig] = relationship(back_populates="images", lazy="raise")

    __table_args__ = (Index("ix_gig_images_gig_id", "gig_id"),)


class GigPackage(BaseModel):
    __tablename__ = "gig_packages"

    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[PackageType] = mapped_column(Enum(PackageType), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)  # smallest currency unit (tyiyn for KGS)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)  # settings.CURRENCY
    delivery_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    revisions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    features: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    gig: Mapped[Gig] = relationship(back_populates="packages", lazy="raise")
    orders: Mapped[list[Order]] = relationship(back_populates="package", lazy="raise")

    __table_args__ = (
        UniqueConstraint("gig_id", "type", name="uq_gig_package_type"),
        Index("ix_gig_packages_gig_id", "gig_id"),
        CheckConstraint("price >= 0", name="ck_gig_packages_price_non_negative"),
        CheckConstraint("delivery_time_days > 0", name="ck_gig_packages_delivery_positive"),
        CheckConstraint("revisions >= 0", name="ck_gig_packages_revisions_non_negative"),
    )


class Order(BaseModel):
    __tablename__ = "orders"

    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="RESTRICT"), nullable=False)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("gig_packages.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus), default=OrderStatus.PENDING_PAYMENT, nullable=False
    )
    escrow_status: Mapped[EscrowStatus] = mapped_column(
        Enum(EscrowStatus), default=EscrowStatus.NONE, nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # smallest currency unit
    currency: Mapped[str] = mapped_column(String(3), nullable=False)  # the package's
    platform_fee: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    seller_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_revisions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Client-supplied Idempotency-Key header: retrying a create returns the same order.
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the buyer was told the seller missed the deadline (sent once).
    late_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The payout that paid the seller for this order; NULL until then.
    payout_id: Mapped[int | None] = mapped_column(
        ForeignKey("payouts.id", ondelete="SET NULL"), nullable=True
    )

    gig: Mapped[Gig] = relationship(back_populates="orders", lazy="raise")
    buyer: Mapped[User] = relationship(
        back_populates="orders_as_buyer", foreign_keys=[buyer_id], lazy="raise"
    )
    seller: Mapped[User] = relationship(
        back_populates="orders_as_seller", foreign_keys=[seller_id], lazy="raise"
    )
    package: Mapped[GigPackage] = relationship(back_populates="orders", lazy="raise")
    reviews: Mapped[list[Review]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="raise"
    )
    messages: Mapped[list[Message]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="raise"
    )
    disputes: Mapped[list[Dispute]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="raise"
    )

    __table_args__ = (
        Index("ix_orders_buyer_id", "buyer_id"),
        Index("ix_orders_seller_id", "seller_id"),
        Index("ix_orders_gig_id", "gig_id"),
        Index("ix_orders_status", "status"),
        Index("ix_orders_escrow_status", "escrow_status"),
        Index("ix_orders_payout_id", "payout_id"),
        UniqueConstraint("buyer_id", "idempotency_key", name="uq_orders_buyer_idempotency_key"),
        CheckConstraint("amount >= 0", name="ck_orders_amount_non_negative"),
        CheckConstraint("platform_fee >= 0", name="ck_orders_fee_non_negative"),
        CheckConstraint("seller_amount >= 0", name="ck_orders_seller_amount_non_negative"),
        CheckConstraint("platform_fee + seller_amount <= amount", name="ck_orders_amount_split"),
        CheckConstraint(
            "revision_count >= 0 AND revision_count <= max_revisions", name="ck_orders_revisions"
        ),
        CheckConstraint("buyer_id <> seller_id", name="ck_orders_not_self"),
    )


class Review(BaseModel):
    __tablename__ = "reviews"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-5
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    seller_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    seller_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped[Order] = relationship(back_populates="reviews", lazy="raise")
    gig: Mapped[Gig] = relationship(back_populates="reviews", lazy="raise")
    reviewer: Mapped[User] = relationship(
        back_populates="reviews_given", foreign_keys=[reviewer_id], lazy="raise"
    )
    seller: Mapped[User] = relationship(
        back_populates="reviews_received", foreign_keys=[seller_id], lazy="raise"
    )

    __table_args__ = (
        UniqueConstraint("order_id", "reviewer_id", name="uq_review_order_reviewer"),
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
        Index("ix_reviews_gig_id", "gig_id"),
        Index("ix_reviews_seller_id", "seller_id"),
        Index("ix_reviews_rating", "rating"),
    )


class Message(BaseModel):
    __tablename__ = "messages"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    receiver_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attachments: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    # What the message is part of: "text" (chat), "delivery" or "revision". The site labels the
    # last two in the reader's language.
    kind: Mapped[str] = mapped_column(String(20), default="text", server_default="text", nullable=False)
    # Contact details were cut out of the text (app/application/contact_filter.py).
    contacts_hidden: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    order: Mapped[Order] = relationship(back_populates="messages", lazy="raise")
    sender: Mapped[User] = relationship(
        back_populates="messages_sent", foreign_keys=[sender_id], lazy="raise"
    )
    receiver: Mapped[User] = relationship(
        back_populates="messages_received", foreign_keys=[receiver_id], lazy="raise"
    )

    __table_args__ = (
        Index("ix_messages_order_id", "order_id"),
        Index("ix_messages_sender_id", "sender_id"),
        Index("ix_messages_receiver_id", "receiver_id"),
        Index("ix_messages_is_read", "is_read"),
    )


class Favorite(BaseModel):
    __tablename__ = "favorites"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False)

    user: Mapped[User] = relationship(back_populates="favorites", lazy="raise")
    gig: Mapped[Gig] = relationship(back_populates="favorites", lazy="raise")

    __table_args__ = (
        UniqueConstraint("user_id", "gig_id", name="uq_favorite_user_gig"),
        Index("ix_favorites_user_id", "user_id"),
        Index("ix_favorites_gig_id", "gig_id"),
    )


class Notification(BaseModel):
    __tablename__ = "notifications"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    # The site writes notifications in the reader's language from `type` and `params`. The English
    # title and message are for types it does not know and for other clients.
    params: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    related_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    related_entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    user: Mapped[User] = relationship(back_populates="notifications", lazy="raise")

    __table_args__ = (
        Index("ix_notifications_user_id", "user_id"),
        Index("ix_notifications_is_read", "is_read"),
    )


class Dispute(BaseModel):
    __tablename__ = "disputes"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    initiator_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    # A DisputeStatus value (stored as text).
    status: Mapped[str] = mapped_column(String(50), default=DisputeStatus.OPEN, nullable=False)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    # A DisputeOutcome value, set when resolved.
    outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)
    refund_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolved_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped[Order] = relationship(back_populates="disputes", lazy="raise")
    initiator: Mapped[User] = relationship(foreign_keys=[initiator_id], lazy="raise")
    resolver: Mapped[User | None] = relationship(foreign_keys=[resolved_by], lazy="raise")

    __table_args__ = (
        Index("ix_disputes_order_id", "order_id"),
        Index("ix_disputes_status", "status"),
        # At most one open dispute per order.
        Index(
            "uq_disputes_one_open_per_order",
            "order_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        CheckConstraint(
            "refund_amount IS NULL OR refund_amount >= 0", name="ck_disputes_refund_non_negative"
        ),
    )

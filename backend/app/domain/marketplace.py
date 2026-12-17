import enum
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Text, Enum, ForeignKey, Integer, Boolean, DateTime, func, Index, UniqueConstraint, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import BaseModel


class GigStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    ACTIVE = "active"
    PAUSED = "paused"
    REJECTED = "rejected"
    DELETED = "deleted"


class PackageType(str, enum.Enum):
    BASIC = "basic"
    STANDARD = "standard"
    PREMIUM = "premium"


class OrderStatus(str, enum.Enum):
    PENDING = "pending"
    ACTIVE = "active"
    DELIVERED = "delivered"
    REVISION = "revision"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    DISPUTED = "disputed"


class EscrowStatus(str, enum.Enum):
    HELD = "held"
    RELEASED = "released"
    REFUNDED = "refunded"
    PARTIAL_REFUND = "partial_refund"


class Category(BaseModel):
    __tablename__ = "categories"
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    icon: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    
    # Relationships
    parent: Mapped[Optional["Category"]] = relationship(back_populates="children", remote_side="Category.id")
    children: Mapped[list["Category"]] = relationship(back_populates="parent")
    gigs: Mapped[list["Gig"]] = relationship(back_populates="category")
    
    __table_args__ = (
        Index("ix_categories_parent_id", "parent_id"),
    )


class Gig(BaseModel):
    __tablename__ = "gigs"
    
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    short_description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[GigStatus] = mapped_column(Enum(GigStatus), default=GigStatus.DRAFT, nullable=False)
    delivery_time_days: Mapped[int] = mapped_column(Integer, nullable=False)  # Base delivery time
    rating: Mapped[float] = mapped_column(default=0.0, nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    views_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    orders_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    requirements: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    faq: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    gallery_images: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    video_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Relationships
    seller: Mapped["User"] = relationship(back_populates="gigs", foreign_keys=[seller_id])
    category: Mapped["Category"] = relationship(back_populates="gigs")
    packages: Mapped[list["GigPackage"]] = relationship(back_populates="gig", cascade="all, delete-orphan")
    orders: Mapped[list["Order"]] = relationship(back_populates="gig")
    reviews: Mapped[list["Review"]] = relationship(back_populates="gig")
    favorites: Mapped[list["Favorite"]] = relationship(back_populates="gig", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_gigs_seller_id", "seller_id"),
        Index("ix_gigs_category_id", "category_id"),
        Index("ix_gigs_status", "status"),
        Index("ix_gigs_rating", "rating"),
    )


class GigPackage(BaseModel):
    __tablename__ = "gig_packages"
    
    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[PackageType] = mapped_column(Enum(PackageType), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)  # Price in smallest currency unit (e.g., cents/tiyn)
    currency: Mapped[str] = mapped_column(String(3), default="KZT", nullable=False)
    delivery_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    revisions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    features: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    
    # Relationships
    gig: Mapped["Gig"] = relationship(back_populates="packages")
    orders: Mapped[list["Order"]] = relationship(back_populates="package")
    
    __table_args__ = (
        UniqueConstraint("gig_id", "type", name="uq_gig_package_type"),
        Index("ix_gig_packages_gig_id", "gig_id"),
    )


class Order(BaseModel):
    __tablename__ = "orders"
    
    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="RESTRICT"), nullable=False)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    package_id: Mapped[int] = mapped_column(ForeignKey("gig_packages.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[OrderStatus] = mapped_column(Enum(OrderStatus), default=OrderStatus.PENDING, nullable=False)
    escrow_status: Mapped[EscrowStatus] = mapped_column(Enum(EscrowStatus), default=EscrowStatus.HELD, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # In smallest currency unit
    currency: Mapped[str] = mapped_column(String(3), default="KZT", nullable=False)
    platform_fee: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    seller_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    requirements: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    delivery_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    revision_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_revisions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    
    # Relationships
    gig: Mapped["Gig"] = relationship(back_populates="orders")
    buyer: Mapped["User"] = relationship(back_populates="orders_as_buyer", foreign_keys=[buyer_id])
    seller: Mapped["User"] = relationship(back_populates="orders_as_seller", foreign_keys=[seller_id])
    package: Mapped["GigPackage"] = relationship(back_populates="orders")
    reviews: Mapped[list["Review"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    messages: Mapped[list["Message"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    disputes: Mapped[list["Dispute"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_orders_buyer_id", "buyer_id"),
        Index("ix_orders_seller_id", "seller_id"),
        Index("ix_orders_gig_id", "gig_id"),
        Index("ix_orders_status", "status"),
        Index("ix_orders_escrow_status", "escrow_status"),
    )


class Review(BaseModel):
    __tablename__ = "reviews"
    
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-5
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    seller_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    seller_responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    order: Mapped["Order"] = relationship(back_populates="reviews")
    gig: Mapped["Gig"] = relationship(back_populates="reviews")
    reviewer: Mapped["User"] = relationship(back_populates="reviews_given", foreign_keys=[reviewer_id])
    seller: Mapped["User"] = relationship(back_populates="reviews_received", foreign_keys=[seller_id])
    
    __table_args__ = (
        UniqueConstraint("order_id", "reviewer_id", name="uq_review_order_reviewer"),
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
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    attachments: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    
    # Relationships
    order: Mapped["Order"] = relationship(back_populates="messages")
    sender: Mapped["User"] = relationship(back_populates="messages_sent", foreign_keys=[sender_id])
    receiver: Mapped["User"] = relationship(back_populates="messages_received", foreign_keys=[receiver_id])
    
    __table_args__ = (
        Index("ix_messages_order_id", "order_id"),
        Index("ix_messages_sender_id", "sender_id"),
        Index("ix_messages_receiver_id", "receiver_id"),
        Index("ix_messages_is_read", "is_read"),
    )


class Transaction(BaseModel):
    __tablename__ = "transactions"
    
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KZT", nullable=False)
    status: Mapped[EscrowStatus] = mapped_column(Enum(EscrowStatus), default=EscrowStatus.HELD, nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)  # payment, release, refund, platform_fee
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # Payment gateway transaction ID
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    order: Mapped["Order"] = relationship(back_populates="transactions")
    user: Mapped["User"] = relationship(back_populates="transactions")
    
    __table_args__ = (
        Index("ix_transactions_order_id", "order_id"),
        Index("ix_transactions_user_id", "user_id"),
        Index("ix_transactions_status", "status"),
    )


class Favorite(BaseModel):
    __tablename__ = "favorites"
    
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    gig_id: Mapped[int] = mapped_column(ForeignKey("gigs.id", ondelete="CASCADE"), nullable=False)
    
    # Relationships
    user: Mapped["User"] = relationship(back_populates="favorites")
    gig: Mapped["Gig"] = relationship(back_populates="favorites")
    
    __table_args__ = (
        UniqueConstraint("user_id", "gig_id", name="uq_favorite_user_gig"),
        Index("ix_favorites_user_id", "user_id"),
        Index("ix_favorites_gig_id", "gig_id"),
    )


class Notification(BaseModel):
    __tablename__ = "notifications"
    
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    related_entity_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    related_entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    action_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Relationships
    user: Mapped["User"] = relationship(back_populates="notifications")
    
    __table_args__ = (
        Index("ix_notifications_user_id", "user_id"),
        Index("ix_notifications_is_read", "is_read"),
    )


class Dispute(BaseModel):
    __tablename__ = "disputes"
    
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    initiator_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="open", nullable=False)  # open, in_review, resolved, closed
    resolution: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    order: Mapped["Order"] = relationship(back_populates="disputes")
    initiator: Mapped["User"] = relationship(foreign_keys=[initiator_id])
    resolver: Mapped[Optional["User"]] = relationship(foreign_keys=[resolved_by])
    
    __table_args__ = (
        Index("ix_disputes_order_id", "order_id"),
        Index("ix_disputes_status", "status"),
    )
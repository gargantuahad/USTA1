from __future__ import annotations

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import BaseModel

if TYPE_CHECKING:
    from app.domain.marketplace import Favorite, Gig, Message, Notification, Order, Review, Transaction


class UserRole(enum.StrEnum):
    BUYER = "buyer"
    SELLER = "seller"
    ADMIN = "admin"


class UserStatus(enum.StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING_VERIFICATION = "pending_verification"


class User(BaseModel):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.BUYER, nullable=False)
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus), default=UserStatus.PENDING_VERIFICATION, nullable=False
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Every relationship is lazy="raise": load what you need explicitly (selectinload/joinedload).
    # Implicit lazy loading does not work with AsyncSession and fails at runtime.
    profile: Mapped[Profile | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan", lazy="raise"
    )
    gigs: Mapped[list[Gig]] = relationship(
        back_populates="seller", foreign_keys="Gig.seller_id", lazy="raise"
    )
    orders_as_buyer: Mapped[list[Order]] = relationship(
        back_populates="buyer", foreign_keys="Order.buyer_id", lazy="raise"
    )
    orders_as_seller: Mapped[list[Order]] = relationship(
        back_populates="seller", foreign_keys="Order.seller_id", lazy="raise"
    )
    reviews_given: Mapped[list[Review]] = relationship(
        back_populates="reviewer", foreign_keys="Review.reviewer_id", lazy="raise"
    )
    reviews_received: Mapped[list[Review]] = relationship(
        back_populates="seller", foreign_keys="Review.seller_id", lazy="raise"
    )
    messages_sent: Mapped[list[Message]] = relationship(
        back_populates="sender", foreign_keys="Message.sender_id", lazy="raise"
    )
    messages_received: Mapped[list[Message]] = relationship(
        back_populates="receiver", foreign_keys="Message.receiver_id", lazy="raise"
    )
    favorites: Mapped[list[Favorite]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    notifications: Mapped[list[Notification]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    transactions: Mapped[list[Transaction]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )


class TokenPurpose(enum.StrEnum):
    VERIFY_EMAIL = "verify_email"
    RESET_PASSWORD = "reset_password"


class UserToken(BaseModel):
    """Single-use token sent by email (verification, password reset).

    Only a SHA-256 hash is stored, so a database leak does not expose usable tokens.
    """

    __tablename__ = "user_tokens"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    purpose: Mapped[TokenPurpose] = mapped_column(Enum(TokenPurpose), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(lazy="raise")

    __table_args__ = (Index("ix_user_tokens_user_id_purpose", "user_id", "purpose"),)


class RefreshToken(BaseModel):
    """Server-side record of an opaque refresh token.

    Tokens rotate on every refresh. All tokens descending from one login share a `family_id`;
    presenting an already-rotated token means it was stolen, and the whole family is revoked.
    """

    __tablename__ = "refresh_tokens"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    family_id: Mapped[str] = mapped_column(String(36), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(lazy="raise")

    __table_args__ = (
        Index("ix_refresh_tokens_user_id", "user_id"),
        Index("ix_refresh_tokens_family_id", "family_id"),
    )


class Profile(BaseModel):
    __tablename__ = "profiles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    languages: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    # 0 = new, 1 = level 1, 2 = level 2, 3 = top rated
    seller_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rating: Mapped[float] = mapped_column(default=0.0, nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_orders: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    response_time_hours: Mapped[float | None] = mapped_column(nullable=True)
    on_time_delivery_rate: Mapped[float | None] = mapped_column(nullable=True)

    user: Mapped[User] = relationship(back_populates="profile", lazy="raise")

import enum
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Text, Enum, ForeignKey, Integer, Boolean, DateTime, func, Index, UniqueConstraint, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import BaseModel


class UserRole(str, enum.Enum):
    BUYER = "buyer"
    SELLER = "seller"
    ADMIN = "admin"


class UserStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING_VERIFICATION = "pending_verification"


class User(BaseModel):
    __tablename__ = "users"
    
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.BUYER, nullable=False)
    status: Mapped[UserStatus] = mapped_column(Enum(UserStatus), default=UserStatus.PENDING_VERIFICATION, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    profile: Mapped[Optional["Profile"]] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    gigs: Mapped[list["Gig"]] = relationship(back_populates="seller", foreign_keys="Gig.seller_id")
    orders_as_buyer: Mapped[list["Order"]] = relationship(back_populates="buyer", foreign_keys="Order.buyer_id")
    orders_as_seller: Mapped[list["Order"]] = relationship(back_populates="seller", foreign_keys="Order.seller_id")
    reviews_given: Mapped[list["Review"]] = relationship(back_populates="reviewer", foreign_keys="Review.reviewer_id")
    reviews_received: Mapped[list["Review"]] = relationship(back_populates="seller", foreign_keys="Review.seller_id")
    messages_sent: Mapped[list["Message"]] = relationship(back_populates="sender", foreign_keys="Message.sender_id")
    messages_received: Mapped[list["Message"]] = relationship(back_populates="receiver", foreign_keys="Message.receiver_id")
    favorites: Mapped[list["Favorite"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Profile(BaseModel):
    __tablename__ = "profiles"
    
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    bio: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    languages: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    seller_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0=New, 1=Level 1, 2=Level 2, 3=Top Rated
    rating: Mapped[float] = mapped_column(default=0.0, nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_orders: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    response_time_hours: Mapped[Optional[float]] = mapped_column(nullable=True)
    on_time_delivery_rate: Mapped[Optional[float]] = mapped_column(nullable=True)
    
    # Relationships
    user: Mapped["User"] = relationship(back_populates="profile")
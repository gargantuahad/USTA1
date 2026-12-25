from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.domain.user import User, UserRole, UserStatus
from app.schemas.common import Language, MediaUrl, ShortText

PUBLIC_NAME_FALLBACK = "Usta user"


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    full_name: str
    avatar_url: str | None = None
    bio: str | None = None
    country: str | None = None
    city: str | None = None
    languages: list[str] = []
    seller_level: int
    rating: float
    review_count: int
    completed_orders: int
    response_time_hours: float | None = None
    on_time_delivery_rate: float | None = None
    created_at: datetime
    updated_at: datetime


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=255)
    bio: str | None = Field(None, max_length=5000)
    country: str | None = Field(None, max_length=100)
    city: str | None = Field(None, max_length=100)
    languages: list[ShortText] | None = Field(None, max_length=20)
    avatar_url: MediaUrl | None = None


class UserResponse(BaseModel):
    """The signed-in user's own account. Contains the email: never return it for other users."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    role: UserRole
    status: UserStatus
    is_verified: bool
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class UserWithProfile(UserResponse):
    profile: ProfileResponse | None = None


class UserPublic(BaseModel):
    """What anyone may see about another user. Build it from a `User` with `profile` loaded."""

    id: int
    role: UserRole
    full_name: str
    avatar_url: str | None = None
    seller_level: int = 0

    @model_validator(mode="before")
    @classmethod
    def _from_user(cls, data: Any) -> Any:
        if isinstance(data, User):
            profile = data.profile
            return {
                "id": data.id,
                "role": data.role,
                "full_name": profile.full_name if profile else PUBLIC_NAME_FALLBACK,
                "avatar_url": profile.avatar_url if profile else None,
                "seller_level": profile.seller_level if profile else 0,
            }
        return data


class PublicUserWithProfile(BaseModel):
    id: int
    role: UserRole
    created_at: datetime
    profile: ProfileResponse | None = None


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=255)
    role: UserRole = UserRole.BUYER
    lang: Language = Field("ru", description="The language of the confirmation email")

    @field_validator("role")
    @classmethod
    def _no_self_service_admin(cls, role: UserRole) -> UserRole:
        if role == UserRole.ADMIN:
            raise ValueError("role must be 'buyer' or 'seller'")
        return role


Password = Field(..., min_length=8, max_length=128)


class EmailRequest(BaseModel):
    email: EmailStr
    lang: Language = Field("ru", description="The language of the email")


class TokenRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=200)


class ResetPasswordRequest(TokenRequest):
    new_password: str = Password


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., max_length=128)
    new_password: str = Password


class Message(BaseModel):
    message: str

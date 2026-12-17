from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.core.security import (
    InvalidTokenError,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.domain.user import Profile, User, UserStatus
from app.schemas.user import RegisterRequest, Token, UserWithProfile
from app.utils.time import utcnow

router = APIRouter()

REFRESH_COOKIE = "refresh_token"


def _issue_tokens(response: Response, user: User) -> Token:
    access_token = create_token(user.id, "access", extra={"role": user.role.value})
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=create_token(user.id, "refresh"),
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path=f"{settings.API_V1_STR}/auth",
    )
    return Token(access_token=access_token, expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)


@router.post("/register", response_model=UserWithProfile, status_code=status.HTTP_201_CREATED)
async def register(user_data: RegisterRequest, db: DbSession) -> User:
    email = user_data.email.lower()
    existing = await db.execute(select(User.id).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    user = User(
        email=email,
        password_hash=hash_password(user_data.password),
        role=user_data.role,
        status=UserStatus.PENDING_VERIFICATION,
        is_verified=False,
    )
    user.profile = Profile(full_name=user_data.full_name, languages=[])
    db.add(user)
    await db.commit()
    # TODO(Phase 2): send a verification email. Until then accounts stay PENDING_VERIFICATION
    # and cannot log in; activate them manually in the database.
    return user


@router.post("/login", response_model=Token)
async def login(
    response: Response,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> Token:
    result = await db.execute(select(User).where(User.email == form_data.username.lower()))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active")

    user.last_login_at = utcnow()
    await db.commit()
    return _issue_tokens(response, user)


@router.post("/refresh", response_model=Token)
async def refresh_token(response: Response, request: Request, db: DbSession) -> Token:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token not found")
    try:
        user_id = decode_token(token, expected_type="refresh")
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        ) from None

    user = await db.get(User, user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    # TODO(Phase 2): store refresh tokens server-side, rotate them and detect reuse.
    return _issue_tokens(response, user)


@router.post("/logout")
async def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(
        key=REFRESH_COOKIE,
        httponly=True,
        secure=True,
        samesite="lax",
        path=f"{settings.API_V1_STR}/auth",
    )
    return {"message": "Successfully logged out"}


@router.get("/me", response_model=UserWithProfile)
async def get_current_user_info(current_user: CurrentUser) -> User:
    return current_user

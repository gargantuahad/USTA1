from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.api.rate_limit import rate_limit
from app.application.auth_tokens import (
    TokenError,
    consume_user_token,
    issue_refresh_token,
    issue_user_token,
    revoke_all_refresh_tokens,
    revoke_refresh_token_family,
    rotate_refresh_token,
)
from app.core.config import settings
from app.core.security import create_access_token, hash_password, hash_password_async, verify_password_async
from app.domain.user import Profile, TokenPurpose, User, UserStatus
from app.infrastructure.email import Email, EmailSender, get_email_sender, send_safely
from app.schemas.user import (
    ChangePasswordRequest,
    EmailRequest,
    Message,
    RegisterRequest,
    ResetPasswordRequest,
    Token,
    TokenRequest,
    UserWithProfile,
)
from app.utils.time import utcnow

router = APIRouter()

REFRESH_COOKIE = "refresh_token"
COOKIE_PATH = f"{settings.API_V1_STR}/auth"
# Compared against when the email is unknown, so a login takes the same time either way.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")

Mailer = Annotated[EmailSender, Depends(get_email_sender)]


def _set_refresh_cookie(response: Response, raw: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=raw,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE, httponly=True, secure=True, samesite="lax", path=COOKIE_PATH)


def _access_token(user: User) -> Token:
    return Token(
        access_token=create_access_token(user.id, user.role.value),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


async def _send_verification(db: DbSession, tasks: BackgroundTasks, mailer: EmailSender, user: User) -> None:
    raw = await issue_user_token(db, user, TokenPurpose.VERIFY_EMAIL)
    await db.commit()
    link = f"{settings.FRONTEND_URL}/verify-email?token={raw}"
    tasks.add_task(
        send_safely,
        mailer,
        Email(
            to=user.email,
            subject="Confirm your email",
            body=(
                f"Welcome to {settings.PROJECT_NAME}!\n\nConfirm your email address:\n{link}\n\n"
                f"The link is valid for {settings.EMAIL_VERIFICATION_EXPIRE_HOURS} hours."
            ),
        ),
    )


async def _find_user_by_email(db: DbSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email.lower()))
    return result.scalar_one_or_none()


@router.post(
    "/register",
    response_model=UserWithProfile,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register", limit=5, window_seconds=3600))],
)
async def register(user_data: RegisterRequest, db: DbSession, tasks: BackgroundTasks, mailer: Mailer) -> User:
    email = user_data.email.lower()
    if await _find_user_by_email(db, email) is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    user = User(
        email=email,
        password_hash=await hash_password_async(user_data.password),
        role=user_data.role,
        status=UserStatus.PENDING_VERIFICATION,
        is_verified=False,
    )
    user.profile = Profile(full_name=user_data.full_name, languages=[])
    db.add(user)
    await db.flush()
    await _send_verification(db, tasks, mailer, user)
    return user


@router.post("/verify-email", response_model=Message)
async def verify_email(body: TokenRequest, db: DbSession) -> Message:
    try:
        user = await consume_user_token(db, body.token, TokenPurpose.VERIFY_EMAIL)
    except TokenError:
        raise HTTPException(status_code=400, detail="Invalid or expired link") from None
    user.is_verified = True
    if user.status == UserStatus.PENDING_VERIFICATION:
        user.status = UserStatus.ACTIVE
    await db.commit()
    return Message(message="Email confirmed")


@router.post(
    "/resend-verification",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("resend-verification", limit=3, window_seconds=3600))],
)
async def resend_verification(
    body: EmailRequest, db: DbSession, tasks: BackgroundTasks, mailer: Mailer
) -> Message:
    user = await _find_user_by_email(db, body.email)
    if user is not None and not user.is_verified and user.status == UserStatus.PENDING_VERIFICATION:
        await _send_verification(db, tasks, mailer, user)
    # Same answer either way, so this cannot be used to find out which emails are registered.
    return Message(message="If the account exists and is unverified, an email has been sent")


@router.post(
    "/forgot-password",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("forgot-password", limit=5, window_seconds=3600))],
)
async def forgot_password(
    body: EmailRequest, db: DbSession, tasks: BackgroundTasks, mailer: Mailer
) -> Message:
    user = await _find_user_by_email(db, body.email)
    if user is not None and user.status != UserStatus.SUSPENDED:
        raw = await issue_user_token(db, user, TokenPurpose.RESET_PASSWORD)
        await db.commit()
        link = f"{settings.FRONTEND_URL}/reset-password?token={raw}"
        tasks.add_task(
            send_safely,
            mailer,
            Email(
                to=user.email,
                subject="Reset your password",
                body=(
                    f"Someone asked to reset the password for your {settings.PROJECT_NAME} account.\n\n"
                    f"Choose a new password:\n{link}\n\n"
                    f"The link is valid for {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes. "
                    "If it was not you, ignore this email."
                ),
            ),
        )
    return Message(message="If the account exists, an email has been sent")


@router.post(
    "/reset-password",
    response_model=Message,
    dependencies=[Depends(rate_limit("reset-password", limit=10, window_seconds=3600))],
)
async def reset_password(body: ResetPasswordRequest, db: DbSession) -> Message:
    try:
        user = await consume_user_token(db, body.token, TokenPurpose.RESET_PASSWORD)
    except TokenError:
        raise HTTPException(status_code=400, detail="Invalid or expired link") from None
    user.password_hash = await hash_password_async(body.new_password)
    # Receiving the email proves ownership of the address.
    user.is_verified = True
    if user.status == UserStatus.PENDING_VERIFICATION:
        user.status = UserStatus.ACTIVE
    await revoke_all_refresh_tokens(db, user.id)
    await db.commit()
    return Message(message="Password changed. Sign in with the new password.")


@router.post(
    "/login",
    response_model=Token,
    dependencies=[Depends(rate_limit("login", limit=10, window_seconds=300))],
)
async def login(
    response: Response,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> Token:
    user = await _find_user_by_email(db, form_data.username)
    password_ok = await verify_password_async(form_data.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.status == UserStatus.PENDING_VERIFICATION:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Email not verified")
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active")

    user.last_login_at = utcnow()
    _set_refresh_cookie(response, await issue_refresh_token(db, user.id))
    await db.commit()
    return _access_token(user)


@router.post(
    "/refresh",
    response_model=Token,
    # Every page load and new tab of a signed-in user refreshes, and many users can share one
    # carrier NAT address. Tokens are random 256-bit values, so this only guards against floods.
    dependencies=[Depends(rate_limit("refresh", limit=120, window_seconds=300))],
)
async def refresh_token(response: Response, request: Request, db: DbSession) -> Token:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token not found")
    try:
        user_id, new_raw = await rotate_refresh_token(db, raw)
    except TokenError:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers=dict(response.headers),
        ) from None

    user = await db.get(User, user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    await db.commit()
    _set_refresh_cookie(response, new_raw)
    return _access_token(user)


@router.post("/logout", response_model=Message)
async def logout(response: Response, request: Request, db: DbSession) -> Message:
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        await revoke_refresh_token_family(db, raw)
        await db.commit()
    _clear_refresh_cookie(response)
    return Message(message="Successfully logged out")


@router.post("/change-password", response_model=Token)
async def change_password(
    body: ChangePasswordRequest, response: Response, current_user: CurrentUser, db: DbSession
) -> Token:
    if not await verify_password_async(body.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    current_user.password_hash = await hash_password_async(body.new_password)
    # Sign out every other device; this one gets a fresh session.
    await revoke_all_refresh_tokens(db, current_user.id)
    _set_refresh_cookie(response, await issue_refresh_token(db, current_user.id))
    await db.commit()
    return _access_token(current_user)


@router.get("/me", response_model=UserWithProfile)
async def get_current_user_info(current_user: CurrentUser) -> User:
    return current_user

"""Business logic for authentication, JWT rotation, and password management."""

from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.password_reset_token import PasswordResetToken
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth_schema import (
    ChangePasswordRequest,
    ForgotPasswordData,
    ForgotPasswordRequest,
    LoginData,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.schemas.user_schema import UserPublic, normalize_indian_mobile
from app.utils.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    UnauthorizedError,
)
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)


settings = get_settings()


def _utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def _find_user_by_identifier(db: Session, identifier: str) -> User | None:
    """Locate a user by normalized email or Indian mobile number."""
    cleaned = identifier.strip()
    if "@" in cleaned:
        return db.scalar(select(User).where(User.email == cleaned.lower()))

    try:
        normalized_mobile = normalize_indian_mobile(cleaned)
    except ValueError:
        return None

    if not normalized_mobile:
        return None
    return db.scalar(select(User).where(User.mobile_number == normalized_mobile))


def _revoke_all_user_refresh_tokens(
    db: Session,
    user_id: uuid.UUID,
    revoked_at: datetime,
) -> None:
    """Revoke every active refresh token belonging to a user."""
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )


def _issue_token_pair(db: Session, user: User) -> tuple[str, str, int]:
    """Create access/refresh JWTs and persist the hashed refresh token."""
    now = _utc_now()
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    refresh_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(refresh_token),
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(refresh_record)

    expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    return access_token, refresh_token, expires_in


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Register a new farmer account after duplicate and password checks."""
    if payload.email:
        existing_email = db.scalar(select(User).where(User.email == payload.email))
        if existing_email is not None:
            raise ConflictError(
                message="An account with this email already exists",
                error_code="DUPLICATE_EMAIL",
            )

    if payload.mobile_number:
        existing_mobile = db.scalar(
            select(User).where(User.mobile_number == payload.mobile_number)
        )
        if existing_mobile is not None:
            raise ConflictError(
                message="An account with this mobile number already exists",
                error_code="DUPLICATE_MOBILE",
            )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        mobile_number=payload.mobile_number,
        hashed_password=hash_password(payload.password),
        preferred_language=payload.preferred_language,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            message="An account with this email or mobile number already exists",
            error_code="DUPLICATE_ACCOUNT",
        ) from exc

    db.refresh(user)
    return user


def login_user(db: Session, payload: LoginRequest) -> LoginData:
    """Authenticate a user via email/mobile and password, issuing JWT tokens."""
    user = _find_user_by_identifier(db, payload.identifier)
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError(
            message="Invalid credentials",
            error_code="INVALID_CREDENTIALS",
        )

    if not user.is_active:
        raise ForbiddenError(
            message="User account is inactive",
            error_code="INACTIVE_USER",
        )

    access_token, refresh_token, expires_in = _issue_token_pair(db, user)
    db.commit()

    return LoginData(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserPublic.model_validate(user),
    )


def refresh_access_token(db: Session, payload: RefreshTokenRequest) -> LoginData:
    """
    Validate and rotate a refresh token inside a database transaction.

    Detects refresh token reuse: if a revoked token is presented again, all
    active refresh tokens for that user are immediately revoked.
    """
    decoded = decode_token(payload.refresh_token, expected_type="refresh")
    token_hash = hash_token(payload.refresh_token)
    now = _utc_now()

    stmt = (
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )
    stored_token = db.scalar(stmt)

    if stored_token is None:
        raise UnauthorizedError(
            message="Invalid refresh token",
            error_code="INVALID_REFRESH_TOKEN",
        )

    if stored_token.revoked_at is not None:
        _revoke_all_user_refresh_tokens(db, stored_token.user_id, now)
        db.commit()
        raise UnauthorizedError(
            message="Refresh token has been revoked",
            error_code="REVOKED_REFRESH_TOKEN",
        )

    if stored_token.expires_at <= now:
        raise UnauthorizedError(
            message="Refresh token has expired",
            error_code="TOKEN_EXPIRED",
        )

    if str(stored_token.user_id) != str(decoded.get("sub")):
        raise UnauthorizedError(
            message="Invalid refresh token",
            error_code="INVALID_REFRESH_TOKEN",
        )

    user = db.get(User, stored_token.user_id)
    if user is None:
        raise UnauthorizedError(
            message="User account not found",
            error_code="USER_NOT_FOUND",
        )
    if not user.is_active:
        raise ForbiddenError(
            message="User account is inactive",
            error_code="INACTIVE_USER",
        )

    stored_token.revoked_at = now
    new_access_token, new_refresh_token, expires_in = _issue_token_pair(db, user)
    db.commit()

    return LoginData(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserPublic.model_validate(user),
    )


def logout_user(
    db: Session,
    current_user: User,
    payload: LogoutRequest | None = None,
) -> None:
    """Revoke the specified refresh token or all active refresh tokens for the user."""
    now = _utc_now()

    if payload and payload.refresh_token:
        decode_token(payload.refresh_token, expected_type="refresh")
        token_hash = hash_token(payload.refresh_token)
        stored_token = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.user_id == current_user.id,
            )
        )
        if stored_token is None:
            raise UnauthorizedError(
                message="Invalid refresh token",
                error_code="INVALID_REFRESH_TOKEN",
            )
        if stored_token.revoked_at is None:
            stored_token.revoked_at = now
    else:
        _revoke_all_user_refresh_tokens(db, current_user.id, now)

    db.commit()


def request_password_reset(
    db: Session,
    payload: ForgotPasswordRequest,
) -> tuple[str, ForgotPasswordData | None]:
    """
    Generate a single-use hashed password reset token without enumerating accounts.

    Only exposes `dev_reset_token` in local development (`ENVIRONMENT=development`
    and `DEBUG=True`), never in production and never via logs.
    """
    generic_message = (
        "If an active account matches the provided identifier, "
        "a password reset token has been generated."
    )
    user = _find_user_by_identifier(db, payload.identifier)
    if user is None or not user.is_active:
        return generic_message, None

    now = _utc_now()
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    raw_reset_token = generate_secure_token(32)
    reset_record = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_reset_token),
        expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
    )
    db.add(reset_record)
    db.commit()

    if settings.ENVIRONMENT == "development" and settings.DEBUG:
        return (
            generic_message,
            ForgotPasswordData(
                dev_reset_token=raw_reset_token,
                expires_in_minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES,
                delivery_note=(
                    "Development mode only: no email or SMS provider is configured. "
                    "Token output is disabled in production."
                ),
            ),
        )

    return generic_message, None


def reset_password(db: Session, payload: ResetPasswordRequest) -> None:
    """Verify a single-use reset token, update password, and revoke all refresh tokens."""
    now = _utc_now()
    token_hash = hash_token(payload.reset_token)

    stmt = (
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
    )
    reset_record = db.scalar(stmt)

    if (
        reset_record is None
        or reset_record.used_at is not None
        or reset_record.revoked_at is not None
    ):
        raise BadRequestError(
            message="Invalid or already used password reset token",
            error_code="INVALID_RESET_TOKEN",
        )

    if reset_record.expires_at <= now:
        raise BadRequestError(
            message="Password reset token has expired",
            error_code="RESET_TOKEN_EXPIRED",
        )

    user = db.get(User, reset_record.user_id)
    if user is None:
        raise BadRequestError(
            message="Invalid password reset token",
            error_code="INVALID_RESET_TOKEN",
        )
    if not user.is_active:
        raise ForbiddenError(
            message="User account is inactive",
            error_code="INACTIVE_USER",
        )

    user.hashed_password = hash_password(payload.new_password)
    reset_record.used_at = now
    _revoke_all_user_refresh_tokens(db, user.id, now)
    db.commit()


def change_password(
    db: Session,
    current_user: User,
    payload: ChangePasswordRequest,
) -> None:
    """Verify current password, update to new password, and revoke all refresh tokens."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise UnauthorizedError(
            message="Current password is incorrect",
            error_code="INVALID_CURRENT_PASSWORD",
        )

    now = _utc_now()
    current_user.hashed_password = hash_password(payload.new_password)
    _revoke_all_user_refresh_tokens(db, current_user.id, now)
    db.commit()

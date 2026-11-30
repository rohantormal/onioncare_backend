"""Password hashing, token hashing, and JWT creation/verification utilities."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any
import uuid

import bcrypt
import jwt

from app.config import get_settings
from app.utils.exceptions import BadRequestError, UnauthorizedError


settings = get_settings()


def hash_password(password: str) -> str:
    """
    Hash a plain-text password with bcrypt.

    Rejects passwords exceeding bcrypt's 72-byte input limit to prevent
    silent truncation.
    """
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise BadRequestError(
            message="Password must not exceed 72 bytes",
            error_code="PASSWORD_TOO_LONG",
        )
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against its stored bcrypt hash."""
    if not plain_password or not hashed_password:
        return False
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    try:
        return bcrypt.checkpw(password_bytes, hashed_password.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def hash_token(raw_token: str) -> str:
    """Compute a deterministic SHA-256 hex digest for storing refresh/reset tokens."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a cryptographically secure URL-safe random token."""
    return secrets.token_urlsafe(nbytes)


def _build_jwt_payload(
    data: dict[str, Any],
    token_type: str,
    expires_delta: timedelta,
) -> dict[str, Any]:
    """Construct standard JWT claims (`sub`, `type`, `iat`, `exp`, `jti`)."""
    now = datetime.now(timezone.utc)
    payload = dict(data)
    if "sub" in payload and payload["sub"] is not None:
        payload["sub"] = str(payload["sub"])
    payload.update(
        {
            "type": token_type,
            "iat": now,
            "exp": now + expires_delta,
            "jti": str(uuid.uuid4()),
        }
    )
    return payload


def create_access_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token with configured expiration."""
    lifetime = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = _build_jwt_payload(data=data, token_type="access", expires_delta=lifetime)
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_refresh_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT refresh token with configured expiration."""
    lifetime = expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = _build_jwt_payload(data=data, token_type="refresh", expires_delta=lifetime)
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_token(token: str, expected_type: str | None = None) -> dict[str, Any]:
    """
    Decode and validate a JWT token's signature, expiration, claims, and type.

    Raises `UnauthorizedError` with specific error codes for expired, malformed,
    or mismatched token types.
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "jti", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError(
            message="Token has expired",
            error_code="TOKEN_EXPIRED",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError(
            message="Invalid authentication token",
            error_code="INVALID_TOKEN",
        ) from exc

    if expected_type and payload.get("type") != expected_type:
        raise UnauthorizedError(
            message=f"Invalid token type; expected '{expected_type}' token",
            error_code="INVALID_TOKEN_TYPE",
        )

    return payload

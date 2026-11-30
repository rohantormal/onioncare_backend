"""FastAPI authentication and role-based authorization dependencies."""

from collections.abc import Callable
import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.utils.exceptions import ForbiddenError, UnauthorizedError
from app.utils.security import decode_token


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Authenticate the caller via Bearer JWT access token and load the User record.

    Raises HTTP 401 if the token is missing, invalid, expired, wrong type,
    or references a non-existent user.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError(
            message="Authentication credentials were not provided",
            error_code="UNAUTHORIZED",
        )

    payload = decode_token(credentials.credentials, expected_type="access")
    raw_user_id = payload.get("sub")
    try:
        user_id = uuid.UUID(str(raw_user_id))
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError(
            message="Invalid token subject",
            error_code="INVALID_TOKEN",
        ) from exc

    user = db.get(User, user_id)
    if user is None:
        raise UnauthorizedError(
            message="Authenticated user account no longer exists",
            error_code="USER_NOT_FOUND",
        )
    return user


def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Ensure the authenticated user account is active (HTTP 403 otherwise)."""
    if not current_user.is_active:
        raise ForbiddenError(
            message="User account is inactive",
            error_code="INACTIVE_USER",
        )
    return current_user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """
    Dependency factory enforcing role-based authorization.

    Uses the existing `farmer` default role when no `role` attribute is present
    on the User model, keeping authorization ready for future admin roles
    without altering database schema unnecessarily.
    """

    def role_checker(
        current_user: User = Depends(get_current_active_user),
    ) -> User:
        user_role = getattr(current_user, "role", "farmer")
        if user_role not in allowed_roles:
            raise ForbiddenError(
                message="Insufficient permissions to access this resource",
                error_code="FORBIDDEN",
            )
        return current_user

    return role_checker

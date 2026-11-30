"""Business logic for authenticated user profile retrieval and updates."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user_schema import UserProfileUpdate
from app.utils.exceptions import ConflictError


def get_user_profile(current_user: User) -> User:
    """Return the authenticated user's profile."""
    return current_user


def update_user_profile(
    db: Session,
    current_user: User,
    payload: UserProfileUpdate,
) -> User:
    """
    Update permitted profile fields for the authenticated user only.

    Protected fields (`id`, `hashed_password`, `is_active`, `is_verified`) are
    never accepted or modified here.
    """
    update_data = payload.model_dump(exclude_unset=True)

    if "mobile_number" in update_data and update_data["mobile_number"] is not None:
        existing_mobile = db.scalar(
            select(User).where(
                User.mobile_number == update_data["mobile_number"],
                User.id != current_user.id,
            )
        )
        if existing_mobile is not None:
            raise ConflictError(
                message="An account with this mobile number already exists",
                error_code="DUPLICATE_MOBILE",
            )

    for field, value in update_data.items():
        setattr(current_user, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            message="Profile update conflicts with an existing account",
            error_code="DUPLICATE_ACCOUNT",
        ) from exc

    db.refresh(current_user)
    return current_user


def update_user_language(
    db: Session,
    current_user: User,
    preferred_language: str,
) -> User:
    """Update preferred language strictly for the authenticated user."""
    current_user.preferred_language = preferred_language
    db.commit()
    db.refresh(current_user)
    return current_user

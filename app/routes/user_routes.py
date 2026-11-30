"""Protected FastAPI routes for authenticated farmer profile management."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.user_schema import (
    ErrorResponse,
    LanguagePreferenceApiResponse,
    LanguagePreferenceData,
    LanguagePreferenceUpdate,
    UserProfileApiResponse,
    UserProfileResponse,
    UserProfileUpdate,
)
from app.services import user_service
from app.utils.dependencies import get_current_active_user, require_roles


router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/profile",
    response_model=UserProfileApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user profile",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Forbidden or inactive account"},
    },
)
def get_profile(
    current_user: User = Depends(require_roles("farmer", "admin")),
) -> UserProfileApiResponse:
    """Return only the authenticated user's profile."""
    user = user_service.get_user_profile(current_user)
    return UserProfileApiResponse(
        success=True,
        message="Profile retrieved successfully",
        data=UserProfileResponse.model_validate(user),
    )


@router.put(
    "/profile",
    response_model=UserProfileApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated user profile",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Forbidden or inactive account"},
        409: {"model": ErrorResponse, "description": "Duplicate mobile number"},
        422: {"model": ErrorResponse, "description": "Disallowed or invalid field"},
    },
)
def update_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> UserProfileApiResponse:
    """Update permitted profile fields for the authenticated user."""
    updated_user = user_service.update_user_profile(
        db=db,
        current_user=current_user,
        payload=payload,
    )
    return UserProfileApiResponse(
        success=True,
        message="Profile updated successfully",
        data=UserProfileResponse.model_validate(updated_user),
    )


@router.put(
    "/language",
    response_model=LanguagePreferenceApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated user's preferred language",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Inactive user account"},
        422: {"model": ErrorResponse, "description": "Unsupported language"},
    },
)
def update_language_preference(
    payload: LanguagePreferenceUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> LanguagePreferenceApiResponse:
    """Update the preferred language (English, Marathi, or Hindi) for the logged-in user."""
    updated_user = user_service.update_user_language(
        db=db,
        current_user=current_user,
        preferred_language=payload.preferred_language,
    )
    return LanguagePreferenceApiResponse(
        success=True,
        message="Language preference updated successfully",
        data=LanguagePreferenceData(
            user_id=updated_user.id,
            preferred_language=updated_user.preferred_language,
        ),
    )

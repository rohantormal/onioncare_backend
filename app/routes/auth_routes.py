"""FastAPI routes for authentication, JWT rotation, and password management."""

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth_schema import (
    ChangePasswordRequest,
    CurrentUserResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    MessageResponse,
    RefreshTokenRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
)
from app.schemas.user_schema import ErrorResponse, UserProfileResponse, UserPublic
from app.services import auth_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new farmer account",
    responses={
        409: {"model": ErrorResponse, "description": "Duplicate email or mobile number"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> RegisterResponse:
    """Register a new user with email and/or Indian mobile number."""
    user = auth_service.register_user(db=db, payload=payload)
    return RegisterResponse(
        success=True,
        message="Registration successful",
        data=UserPublic.model_validate(user),
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Login with email or mobile number",
    responses={
        401: {"model": ErrorResponse, "description": "Invalid credentials"},
        403: {"model": ErrorResponse, "description": "Inactive user account"},
    },
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> LoginResponse:
    """Authenticate a user and issue JWT access and refresh tokens."""
    login_data = auth_service.login_user(db=db, payload=payload)
    return LoginResponse(
        success=True,
        message="Login successful",
        data=login_data,
    )


@router.post(
    "/refresh-token",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token and issue new tokens",
    responses={
        401: {"model": ErrorResponse, "description": "Invalid, expired, or revoked token"},
        403: {"model": ErrorResponse, "description": "Inactive user account"},
    },
)
def refresh_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> LoginResponse:
    """Validate and revoke the current refresh token, returning a fresh token pair."""
    login_data = auth_service.refresh_access_token(db=db, payload=payload)
    return LoginResponse(
        success=True,
        message="Token refreshed successfully",
        data=login_data,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Logout and revoke refresh token(s)",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized or invalid token"},
    },
)
def logout(
    payload: LogoutRequest | None = Body(default=None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke the supplied refresh token or all active refresh tokens for the user."""
    auth_service.logout_user(db=db, current_user=current_user, payload=payload)
    return MessageResponse(
        success=True,
        message="Logout successful",
        data=None,
    )


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Inactive user account"},
    },
)
def get_me(
    current_user: User = Depends(get_current_active_user),
) -> CurrentUserResponse:
    """Return the currently authenticated user's details."""
    return CurrentUserResponse(
        success=True,
        message="Authenticated user retrieved",
        data=UserProfileResponse.model_validate(current_user),
    )


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    status_code=status.HTTP_200_OK,
    summary="Request a single-use password reset token",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> ForgotPasswordResponse:
    """Generate a hashed single-use reset token without leaking account existence."""
    message, dev_data = auth_service.request_password_reset(db=db, payload=payload)
    return ForgotPasswordResponse(
        success=True,
        message=message,
        data=dev_data,
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Reset password with a valid reset token",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid or expired reset token"},
        403: {"model": ErrorResponse, "description": "Inactive user account"},
    },
)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Reset the user's password, consume the reset token, and revoke active sessions."""
    auth_service.reset_password(db=db, payload=payload)
    return MessageResponse(
        success=True,
        message="Password reset successful",
        data=None,
    )


@router.post(
    "/change-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change password while logged in",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized or wrong current password"},
        403: {"model": ErrorResponse, "description": "Inactive user account"},
    },
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Verify current password, update to new password, and revoke active refresh tokens."""
    auth_service.change_password(
        db=db,
        current_user=current_user,
        payload=payload,
    )
    return MessageResponse(
        success=True,
        message="Password changed successfully",
        data=None,
    )

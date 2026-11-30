"""Pydantic schemas for authentication, JWT tokens, and password management."""

from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.user_schema import (
    UserProfileResponse,
    UserPublic,
    normalize_indian_mobile,
    validate_strong_password,
)


class RegisterRequest(BaseModel):
    """Request payload for farmer registration."""

    full_name: str = Field(..., min_length=2, max_length=150, examples=["Test Farmer"])
    email: EmailStr | None = Field(default=None, examples=["farmer@example.com"])
    mobile_number: str | None = Field(default=None, examples=["9876543210"])
    password: str = Field(..., min_length=8, examples=["StrongPassword@123"])
    preferred_language: Literal["English", "Marathi", "Hindi"] = Field(
        default="English",
        examples=["Marathi"],
    )

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        """Trim whitespace and validate non-empty full name."""
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return stripped

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        """Normalize email address to lowercase."""
        return str(value).strip().lower() if value is not None else None

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, value: str | None) -> str | None:
        """Validate Indian mobile format when provided."""
        return normalize_indian_mobile(value)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        """Enforce strong password rules."""
        return validate_strong_password(value)

    @model_validator(mode="after")
    def require_email_or_mobile(self) -> "RegisterRequest":
        """Ensure at least one login identifier (email or mobile) is supplied."""
        if not self.email and not self.mobile_number:
            raise ValueError("At least one of email or mobile_number is required.")
        return self


class LoginRequest(BaseModel):
    """Request payload for login via email or mobile number."""

    identifier: str = Field(
        ...,
        min_length=3,
        max_length=255,
        examples=["farmer@example.com"],
    )
    password: str = Field(..., min_length=1, examples=["StrongPassword@123"])

    @field_validator("identifier")
    @classmethod
    def clean_identifier(cls, value: str) -> str:
        """Trim whitespace from email or mobile identifier."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("Login identifier cannot be empty.")
        return stripped


class RefreshTokenRequest(BaseModel):
    """Request payload for rotating a JWT refresh token."""

    refresh_token: str = Field(..., min_length=10)


class LogoutRequest(BaseModel):
    """Optional request payload to revoke a specific refresh token on logout."""

    refresh_token: str | None = Field(default=None, min_length=10)


class ForgotPasswordRequest(BaseModel):
    """Request payload to initiate password reset via email or mobile number."""

    identifier: str = Field(..., min_length=3, max_length=255, examples=["farmer@example.com"])

    @field_validator("identifier")
    @classmethod
    def clean_identifier(cls, value: str) -> str:
        """Trim whitespace from identifier."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("Identifier cannot be empty.")
        return stripped


class ResetPasswordRequest(BaseModel):
    """Request payload to reset password using a single-use reset token."""

    reset_token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, examples=["NewStrongPassword@123"])

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        """Enforce strong password rules."""
        return validate_strong_password(value)


class ChangePasswordRequest(BaseModel):
    """Request payload for changing password while authenticated."""

    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, examples=["NewStrongPassword@123"])

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        """Enforce strong password rules."""
        return validate_strong_password(value)

    @model_validator(mode="after")
    def passwords_must_differ(self) -> "ChangePasswordRequest":
        """Prevent reusing the exact same current password."""
        if self.current_password == self.new_password:
            raise ValueError("New password must be different from current password.")
        return self


class RegisterResponse(BaseModel):
    """Response returned upon successful user registration."""

    success: bool = True
    message: str = "Registration successful"
    data: UserPublic


class LoginData(BaseModel):
    """Tokens and user summary returned on login or token refresh."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic


class LoginResponse(BaseModel):
    """Response returned upon successful login or refresh rotation."""

    success: bool = True
    message: str = "Login successful"
    data: LoginData


class CurrentUserResponse(BaseModel):
    """Response returned by GET /api/v1/auth/me."""

    success: bool = True
    message: str = "Authenticated user retrieved"
    data: UserProfileResponse


class ForgotPasswordData(BaseModel):
    """Development-only reset token payload (never returned in production)."""

    dev_reset_token: str
    expires_in_minutes: int
    delivery_note: str


class ForgotPasswordResponse(BaseModel):
    """Response returned by POST /api/v1/auth/forgot-password."""

    success: bool = True
    message: str
    data: ForgotPasswordData | None = None


class MessageResponse(BaseModel):
    """Standard success message response without sensitive data."""

    success: bool = True
    message: str
    data: None = None

"""Pydantic schemas and shared validators for User data."""

from datetime import datetime
import re
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


INDIAN_MOBILE_REGEX = re.compile(r"^[6-9]\d{9}$")
SPECIAL_CHAR_REGEX = re.compile(r"[!@#$%^&*()\-_=+\[\]{}|;:'\",.<>?/\\`~]")


def normalize_indian_mobile(value: str | None) -> str | None:
    """
    Validate and normalize an Indian mobile number to 10 digits.

    Accepts formats like `9876543210`, `+919876543210`, or `91 9876543210`.
    """
    if value is None:
        return None
    cleaned = re.sub(r"[\s\-()]", "", value.strip())
    if not cleaned:
        return None
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        cleaned = cleaned[1:]

    if not INDIAN_MOBILE_REGEX.match(cleaned):
        raise ValueError(
            "Invalid Indian mobile number. Must be 10 digits starting with 6-9."
        )
    return cleaned


def validate_strong_password(password: str) -> str:
    """Enforce strong password rules (min 8 chars, <=72 bytes, mixed case, digit, symbol)."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 bytes.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must contain at least one digit.")
    if not SPECIAL_CHAR_REGEX.search(password):
        raise ValueError("Password must contain at least one special character.")
    return password


class UserPublic(BaseModel):
    """Safe public user representation returned in auth responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: EmailStr | None = None
    mobile_number: str | None = None
    preferred_language: Literal["English", "Marathi", "Hindi"]


class UserProfileResponse(BaseModel):
    """Detailed authenticated user profile excluding sensitive fields."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: EmailStr | None = None
    mobile_number: str | None = None
    profile_image: str | None = None
    preferred_language: Literal["English", "Marathi", "Hindi"]
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime


class UserProfileUpdate(BaseModel):
    """Permitted profile update fields for the authenticated user."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    mobile_number: str | None = Field(default=None, max_length=20)
    preferred_language: Literal["English", "Marathi", "Hindi"] | None = None
    profile_image: str | None = Field(default=None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str | None) -> str | None:
        """Trim and validate full name when provided."""
        if value is None:
            return None
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("Full name must contain at least 2 non-space characters.")
        return stripped

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, value: str | None) -> str | None:
        """Validate and normalize mobile number when provided."""
        return normalize_indian_mobile(value)


class UserProfileApiResponse(BaseModel):
    """Standard API envelope wrapping UserProfileResponse."""

    success: bool = True
    message: str
    data: UserProfileResponse


class LanguagePreferenceUpdate(BaseModel):
    """Request payload for updating the authenticated user's preferred language."""

    preferred_language: Literal["English", "Marathi", "Hindi"] = Field(
        ...,
        examples=["Marathi"],
    )


class LanguagePreferenceData(BaseModel):
    """Updated language preference response payload."""

    user_id: uuid.UUID
    preferred_language: Literal["English", "Marathi", "Hindi"]


class LanguagePreferenceApiResponse(BaseModel):
    """Standard API envelope wrapping LanguagePreferenceData."""

    success: bool = True
    message: str = "Language preference updated successfully"
    data: LanguagePreferenceData


class ErrorResponse(BaseModel):
    """Standardized error response schema for Swagger documentation."""

    success: bool = False
    message: str
    error_code: str
    details: Any = None

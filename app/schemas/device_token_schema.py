"""Pydantic schemas for FCM Device Token registration and management."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceTokenRegisterRequest(BaseModel):
    """Request payload for registering or refreshing an FCM device token."""

    device_token: str = Field(..., min_length=10, max_length=512)
    platform: Literal["android", "ios", "web"] = Field(..., examples=["android"])

    @field_validator("device_token")
    @classmethod
    def clean_token(cls, value: str) -> str:
        """Trim whitespace and ensure token is non-empty."""
        stripped = value.strip()
        if len(stripped) < 10:
            raise ValueError("Device token is too short.")
        return stripped

    @field_validator("platform", mode="before")
    @classmethod
    def normalize_platform(cls, value: str) -> str:
        """Normalize platform string to lowercase."""
        return value.strip().lower() if isinstance(value, str) else value


class DeviceTokenResponse(BaseModel):
    """Privacy-safe device token view masking the raw FCM registration string."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    platform: str
    token_preview: str
    is_active: bool
    last_used_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DeviceTokenApiResponse(BaseModel):
    """Standard API envelope wrapping a single DeviceTokenResponse."""

    success: bool = True
    message: str
    data: DeviceTokenResponse


class DeviceTokenListApiResponse(BaseModel):
    """Standard API envelope wrapping a user's registered devices."""

    success: bool = True
    message: str = "Device tokens retrieved successfully"
    data: list[DeviceTokenResponse]

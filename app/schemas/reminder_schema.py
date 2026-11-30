"""Pydantic schemas for Spray, Irrigation, Fertilizer, and Crop-Care Reminders."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common_schema import PaginatedData
from app.utils.timezone_utils import validate_timezone_name


ReminderTypeLiteral = Literal[
    "spray_reminder",
    "irrigation_reminder",
    "fertilizer_reminder",
    "crop_inspection",
    "field_sanitation",
    "weed_management",
    "crop_tip",
    "harvest_preparation",
]


class ReminderCreate(BaseModel):
    """Request payload for scheduling a user-configured or verified-guidance reminder."""

    farm_id: uuid.UUID | None = None
    disease_id: uuid.UUID | None = None
    spray_recommendation_id: uuid.UUID | None = None
    fertilizer_id: uuid.UUID | None = None
    title: str = Field(..., min_length=2, max_length=200)
    description: str | None = None
    reminder_type: ReminderTypeLiteral
    scheduled_at: datetime
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    repeat_rule: Literal["daily", "weekly", "monthly"] | None = None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        """Validate IANA timezone string."""
        return validate_timezone_name(value)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        """Trim whitespace from title."""
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("Reminder title must be at least 2 characters.")
        return stripped


class ReminderUpdate(BaseModel):
    """Request payload for updating an existing reminder."""

    model_config = ConfigDict(extra="forbid")

    farm_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    scheduled_at: datetime | None = None
    timezone: str | None = Field(default=None, max_length=64)
    repeat_rule: Literal["daily", "weekly", "monthly"] | None = None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        """Validate IANA timezone string."""
        if value is None:
            return None
        return validate_timezone_name(value)


class ReminderResponse(BaseModel):
    """Serialized reminder entry with safety/verification metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    farm_id: uuid.UUID | None = None
    disease_id: uuid.UUID | None = None
    spray_recommendation_id: uuid.UUID | None = None
    fertilizer_id: uuid.UUID | None = None
    title: str
    description: str | None = None
    reminder_type: str
    scheduled_at: datetime
    timezone: str
    status: str
    repeat_rule: str | None = None
    retry_count: int
    last_error: str | None = None
    last_sent_at: datetime | None = None
    is_user_configured: bool
    source_reference: str | None = None
    verification_status: str
    disclaimer: str = (
        "Scheduling aid only; verify weather, crop condition, and approved product labels before acting."
    )
    created_at: datetime
    updated_at: datetime


class ReminderApiResponse(BaseModel):
    """Standard API envelope wrapping a single ReminderResponse."""

    success: bool = True
    message: str
    data: ReminderResponse


class ReminderListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated reminders."""

    success: bool = True
    message: str = "Reminders retrieved successfully"
    data: PaginatedData[ReminderResponse]

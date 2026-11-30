"""Pydantic schemas for User Notification Preferences."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.utils.timezone_utils import validate_quiet_hour_str, validate_timezone_name


class NotificationPreferenceResponse(BaseModel):
    """Serialized user notification preference settings."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    push_enabled: bool
    disease_alerts_enabled: bool
    spray_reminders_enabled: bool
    irrigation_reminders_enabled: bool
    fertilizer_reminders_enabled: bool
    crop_tips_enabled: bool
    report_notifications_enabled: bool
    preferred_language: Literal["English", "Marathi", "Hindi"]
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    timezone: str
    created_at: datetime
    updated_at: datetime


class NotificationPreferenceUpdate(BaseModel):
    """Request payload for updating notification preferences and quiet hours."""

    model_config = ConfigDict(extra="forbid")

    push_enabled: bool | None = None
    disease_alerts_enabled: bool | None = None
    spray_reminders_enabled: bool | None = None
    irrigation_reminders_enabled: bool | None = None
    fertilizer_reminders_enabled: bool | None = None
    crop_tips_enabled: bool | None = None
    report_notifications_enabled: bool | None = None
    preferred_language: Literal["English", "Marathi", "Hindi"] | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    timezone: str | None = None

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def check_quiet_hours(cls, value: str | None) -> str | None:
        """Validate HH:MM 24-hour format."""
        return validate_quiet_hour_str(value)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        """Validate IANA timezone string."""
        if value is None:
            return None
        return validate_timezone_name(value)

    @model_validator(mode="after")
    def validate_quiet_pair(self) -> "NotificationPreferenceUpdate":
        """Ensure quiet_hours_start and quiet_hours_end are paired when set."""
        if (self.quiet_hours_start is None) != (self.quiet_hours_end is None):
            if "quiet_hours_start" in self.model_fields_set or "quiet_hours_end" in self.model_fields_set:
                raise ValueError(
                    "Both quiet_hours_start and quiet_hours_end must be provided together."
                )
        return self


class NotificationPreferenceApiResponse(BaseModel):
    """Standard API envelope wrapping NotificationPreferenceResponse."""

    success: bool = True
    message: str
    data: NotificationPreferenceResponse

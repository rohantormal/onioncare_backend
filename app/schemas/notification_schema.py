"""Pydantic schemas for Notifications, Delivery Logs, and Admin Notifications."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common_schema import PaginatedData


NotificationTypeLiteral = Literal[
    "disease_alert",
    "scan_completed",
    "spray_reminder",
    "irrigation_reminder",
    "fertilizer_reminder",
    "crop_tip",
    "report_ready",
    "general",
    "admin_announcement",
]


class NotificationResponse(BaseModel):
    """Serialized notification record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    message: str
    notification_type: str
    related_scan_id: uuid.UUID | None = None
    related_farm_id: uuid.UUID | None = None
    related_reminder_id: uuid.UUID | None = None
    is_read: bool
    read_at: datetime | None = None
    scheduled_at: datetime | None = None
    sent_at: datetime | None = None
    status: str
    language: str
    created_at: datetime
    updated_at: datetime


class NotificationApiResponse(BaseModel):
    """Standard API envelope wrapping a single NotificationResponse."""

    success: bool = True
    message: str
    data: NotificationResponse


class NotificationListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated notifications."""

    success: bool = True
    message: str = "Notifications retrieved successfully"
    data: PaginatedData[NotificationResponse]


class UnreadCountData(BaseModel):
    """Unread notification counter payload."""

    unread_count: int


class UnreadCountApiResponse(BaseModel):
    """Standard API envelope wrapping UnreadCountData."""

    success: bool = True
    message: str = "Unread notification count retrieved successfully"
    data: UnreadCountData


class AdminCreateNotificationRequest(BaseModel):
    """Admin payload for sending a targeted notification to a user."""

    user_id: uuid.UUID
    title: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=2)
    notification_type: NotificationTypeLiteral = "admin_announcement"
    language: Literal["English", "Marathi", "Hindi"] = "English"
    send_push: bool = True


class NotificationDeliveryLogResponse(BaseModel):
    """Serialized push notification delivery attempt log."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    notification_id: uuid.UUID
    device_token_id: uuid.UUID | None = None
    provider: str
    delivery_status: str
    provider_message_id: str | None = None
    error_code: str | None = None
    attempted_at: datetime


class NotificationDeliveryLogListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated delivery logs."""

    success: bool = True
    message: str = "Delivery logs retrieved successfully"
    data: PaginatedData[NotificationDeliveryLogResponse]

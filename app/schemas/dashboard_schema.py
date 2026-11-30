"""Pydantic schemas for the Farmer Dashboard API."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict


class DashboardFarmerSummary(BaseModel):
    """Compact farmer summary displayed on the dashboard."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    preferred_language: Literal["English", "Marathi", "Hindi"]


class DashboardStatistics(BaseModel):
    """Aggregated farm and scan counts for the authenticated farmer."""

    total_farms: int
    total_scans: int
    healthy_scans: int
    disease_detected: int


class DashboardRecentScanItem(BaseModel):
    """Summary of a recent onion leaf scan."""

    id: uuid.UUID
    farm_id: uuid.UUID | None = None
    farm_name: str | None = None
    image_url: str
    status: str
    disease_name: str | None = None
    confidence_score: float | None = None
    created_at: datetime


class DashboardNotificationItem(BaseModel):
    """Summary of a recent notification for the farmer."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    message: str
    notification_type: str
    is_read: bool
    created_at: datetime


class DashboardCropTipItem(BaseModel):
    """Summary of a localized healthy onion crop tip."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    category: str
    language: str
    crop_stage: str | None = None


class DashboardData(BaseModel):
    """Complete dashboard payload returned by GET /api/v1/dashboard."""

    farmer: DashboardFarmerSummary
    statistics: DashboardStatistics
    recent_scans: list[DashboardRecentScanItem]
    recent_notifications: list[DashboardNotificationItem]
    crop_tips: list[DashboardCropTipItem]


class DashboardApiResponse(BaseModel):
    """Standard API envelope for the Farmer Dashboard."""

    success: bool = True
    message: str = "Dashboard data retrieved successfully"
    data: DashboardData

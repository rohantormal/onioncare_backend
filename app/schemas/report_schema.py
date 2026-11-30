"""Pydantic schemas for Phase 7 Date-wise Scan Reports and Recommendation Reports."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel

from app.schemas.common_schema import PaginatedData


class ScanReportItem(BaseModel):
    """Single row in the date-wise paginated scan report."""

    scan_id: uuid.UUID
    scan_date: datetime
    farm_id: uuid.UUID | None = None
    farm_name: str | None = None
    predicted_disease: str | None = None
    confidence: float | None = None
    prediction_status: str | None = None
    scan_status: str


class ScanReportListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated scan reports."""

    success: bool = True
    message: str = "Scan reports retrieved successfully"
    data: PaginatedData[ScanReportItem]


class RecommendationReportItem(BaseModel):
    """Recommendation history report row with explicit verification metadata."""

    id: uuid.UUID
    scan_id: uuid.UUID
    disease_name: str | None = None
    recommendation_types: list[str]
    recommendation_details: dict[str, Any]
    verification_status: str
    created_at: datetime


class RecommendationReportListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated recommendation reports."""

    success: bool = True
    message: str = "Recommendation reports retrieved successfully"
    data: PaginatedData[RecommendationReportItem]

"""Pydantic schemas for Scan Upload and Scan History endpoints."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict

from app.schemas.common_schema import PaginatedData


class ScanUploadData(BaseModel):
    """Response payload after uploading and validating an onion leaf image."""

    model_config = ConfigDict(from_attributes=True)

    scan_id: uuid.UUID
    farm_id: uuid.UUID | None = None
    image_url: str
    image_size: int | None = None
    image_format: str | None = None
    status: str
    quality_warning: str | None = None
    created_at: datetime


class ScanUploadApiResponse(BaseModel):
    """Standard API envelope wrapping ScanUploadData."""

    success: bool = True
    message: str = "Onion leaf image uploaded successfully"
    data: ScanUploadData


class ScanHistoryItem(BaseModel):
    """Compact scan history record owned by the authenticated user."""

    scan_id: uuid.UUID
    farm_id: uuid.UUID | None = None
    farm_name: str | None = None
    image_url: str
    status: str
    disease_name: str | None = None
    confidence_score: float | None = None
    prediction_status: str | None = None
    is_model_prediction: bool | None = None
    model_version: str | None = None
    created_at: datetime


class ScanHistoryListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated user scan history."""

    success: bool = True
    message: str = "Scan history retrieved successfully"
    data: PaginatedData[ScanHistoryItem]


class ScanHistoryDetailApiResponse(BaseModel):
    """Standard API envelope wrapping a single ScanHistoryItem."""

    success: bool = True
    message: str = "Scan details retrieved successfully"
    data: ScanHistoryItem

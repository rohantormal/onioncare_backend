"""Pydantic schemas for AI Scan Analysis and Scan Result endpoints."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel


class ScanAnalysisData(BaseModel):
    """Structured prediction response returned by analyze and result endpoints."""

    scan_id: uuid.UUID
    disease_id: uuid.UUID | None = None
    prediction: str | None = None
    confidence: float
    status: str
    prediction_status: str
    is_model_prediction: bool
    model_version: str | None = None
    is_uncertain: bool
    disclaimer: str
    details: dict[str, Any] | None = None
    analyzed_at: datetime


class ScanAnalysisApiResponse(BaseModel):
    """Standard API envelope wrapping ScanAnalysisData."""

    success: bool = True
    message: str
    data: ScanAnalysisData

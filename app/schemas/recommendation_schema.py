"""Pydantic schemas for Scan-based Recommendations, History, and Admin Controls."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common_schema import PaginatedData
from app.schemas.crop_tip_schema import CropTipResponse
from app.schemas.fertilizer_schema import FertilizerRecommendationResponse
from app.schemas.organic_treatment_schema import OrganicTreatmentResponse
from app.schemas.spray_schema import SprayRecommendationResponse
from app.schemas.treatment_schema import DiseaseTreatmentResponse


class ScanRecommendationDiseaseInfo(BaseModel):
    """Predicted disease summary attached to scan-based recommendations."""

    disease_id: uuid.UUID | None = None
    name: str | None = None
    slug: str | None = None
    confidence: float
    prediction_status: str
    is_model_prediction: bool


class ScanRecommendationsData(BaseModel):
    """Unified verified recommendation bundle derived from a saved scan result."""

    scan_id: uuid.UUID
    recommendation_status: str
    notice: str
    disease: ScanRecommendationDiseaseInfo
    treatment: list[DiseaseTreatmentResponse]
    spray_recommendations: list[SprayRecommendationResponse]
    fertilizer_recommendations: list[FertilizerRecommendationResponse]
    organic_treatments: list[OrganicTreatmentResponse]
    preventive_tips: list[CropTipResponse]


class ScanRecommendationsApiResponse(BaseModel):
    """Standard API envelope wrapping ScanRecommendationsData."""

    success: bool = True
    message: str = "Recommendations fetched successfully"
    data: ScanRecommendationsData


class RecommendationHistoryItem(BaseModel):
    """Serialized recommendation history record belonging to a user."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    scan_id: uuid.UUID
    disease_id: uuid.UUID | None = None
    disease_name: str | None = None
    recommendation_ids: dict[str, Any]
    recommendation_status: str
    summary_notes: str | None = None
    created_at: datetime


class RecommendationHistoryListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated recommendation history."""

    success: bool = True
    message: str = "Recommendation history retrieved successfully"
    data: PaginatedData[RecommendationHistoryItem]


class AdminVerificationUpdate(BaseModel):
    """Admin payload for updating verification status and required source reference."""

    is_verified: bool
    source_reference: str | None = Field(default=None, max_length=500)


class AdminActiveStatusUpdate(BaseModel):
    """Admin payload for toggling active/inactive visibility."""

    is_active: bool

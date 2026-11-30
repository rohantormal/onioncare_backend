"""Pydantic schemas for Spray Recommendation endpoints."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.common_schema import PaginatedData


class SprayRecommendationCreate(BaseModel):
    """Admin payload for creating a spray recommendation record."""

    disease_id: uuid.UUID
    product_name: str = Field(..., min_length=2, max_length=200)
    active_ingredient: str = Field(..., min_length=2, max_length=200)
    product_category: str | None = Field(default=None, max_length=100)
    purpose: str | None = None
    dosage: str = Field(..., min_length=1, max_length=100)
    dosage_unit: str = Field(..., min_length=1, max_length=50)
    application_method: str = Field(..., min_length=5)
    application_timing: str | None = Field(default=None, max_length=255)
    repeat_interval: str | None = Field(default=None, max_length=150)
    precautions: str | None = None
    pre_harvest_interval: str | None = Field(default=None, max_length=100)
    crop_restriction: str | None = Field(default=None, max_length=255)
    region_restriction: str | None = Field(default=None, max_length=255)
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool = False
    is_active: bool = True


class SprayRecommendationUpdate(BaseModel):
    """Admin payload for updating a spray recommendation record."""

    model_config = ConfigDict(extra="forbid")

    product_name: str | None = Field(default=None, min_length=2, max_length=200)
    active_ingredient: str | None = Field(default=None, min_length=2, max_length=200)
    product_category: str | None = Field(default=None, max_length=100)
    purpose: str | None = None
    dosage: str | None = Field(default=None, min_length=1, max_length=100)
    dosage_unit: str | None = Field(default=None, min_length=1, max_length=50)
    application_method: str | None = Field(default=None, min_length=5)
    application_timing: str | None = Field(default=None, max_length=255)
    repeat_interval: str | None = Field(default=None, max_length=150)
    precautions: str | None = None
    pre_harvest_interval: str | None = Field(default=None, max_length=100)
    crop_restriction: str | None = Field(default=None, max_length=255)
    region_restriction: str | None = Field(default=None, max_length=255)
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool | None = None
    is_active: bool | None = None


class SprayRecommendationResponse(BaseModel):
    """Serialized spray recommendation with explicit verification status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    disease_id: uuid.UUID
    disease_name: str | None = None
    product_name: str
    active_ingredient: str
    product_category: str | None = None
    purpose: str | None = None
    dosage: str
    dosage_unit: str
    application_method: str
    application_timing: str | None = None
    repeat_interval: str | None = None
    precautions: str | None = None
    pre_harvest_interval: str | None = None
    crop_restriction: str | None = None
    region_restriction: str | None = None
    source_reference: str | None = None
    is_verified: bool
    is_active: bool
    last_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def recommendation_status(self) -> str:
        """Return 'verified' only when verified with a valid source reference."""
        return (
            "verified"
            if (self.is_verified and bool(self.source_reference))
            else "not_verified"
        )


class SprayRecommendationDiseaseBundle(BaseModel):
    """Disease-specific spray response guaranteeing safe handling when unverified."""

    disease_id: uuid.UUID
    disease_name: str
    recommendation_status: str
    notice: str
    items: list[SprayRecommendationResponse]


class SprayRecommendationApiResponse(BaseModel):
    """Standard API envelope wrapping a single SprayRecommendationResponse."""

    success: bool = True
    message: str
    data: SprayRecommendationResponse


class SprayRecommendationListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated spray recommendations."""

    success: bool = True
    message: str
    data: PaginatedData[SprayRecommendationResponse]


class SprayDiseaseBundleApiResponse(BaseModel):
    """Standard API envelope wrapping disease-specific spray guidance."""

    success: bool = True
    message: str
    data: SprayRecommendationDiseaseBundle

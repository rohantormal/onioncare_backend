"""Pydantic schemas for Fertilizer Guide endpoints."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.common_schema import PaginatedData


class FertilizerCreate(BaseModel):
    """Admin payload for creating a fertilizer information entry."""

    name: str = Field(..., min_length=2, max_length=150)
    fertilizer_type: str = Field(..., min_length=2, max_length=100)
    nutrient_composition: str = Field(..., min_length=2, max_length=255)
    nitrogen_info: str | None = Field(default=None, max_length=150)
    phosphorus_info: str | None = Field(default=None, max_length=150)
    potassium_info: str | None = Field(default=None, max_length=150)
    crop_stage: str = Field(..., min_length=2, max_length=100)
    dosage: str = Field(..., min_length=1, max_length=100)
    dosage_unit: str = Field(..., min_length=1, max_length=50)
    application_method: str = Field(..., min_length=5)
    soil_considerations: str | None = None
    irrigation_considerations: str | None = None
    precautions: str | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool = False
    is_active: bool = True


class FertilizerUpdate(BaseModel):
    """Admin payload for updating a fertilizer information entry."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=150)
    fertilizer_type: str | None = Field(default=None, min_length=2, max_length=100)
    nutrient_composition: str | None = Field(default=None, min_length=2, max_length=255)
    nitrogen_info: str | None = Field(default=None, max_length=150)
    phosphorus_info: str | None = Field(default=None, max_length=150)
    potassium_info: str | None = Field(default=None, max_length=150)
    crop_stage: str | None = Field(default=None, min_length=2, max_length=100)
    dosage: str | None = Field(default=None, min_length=1, max_length=100)
    dosage_unit: str | None = Field(default=None, min_length=1, max_length=50)
    application_method: str | None = Field(default=None, min_length=5)
    soil_considerations: str | None = None
    irrigation_considerations: str | None = None
    precautions: str | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool | None = None
    is_active: bool | None = None


class FertilizerResponse(BaseModel):
    """Serialized fertilizer guidance entry with explicit verification status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    fertilizer_type: str
    nutrient_composition: str
    nitrogen_info: str | None = None
    phosphorus_info: str | None = None
    potassium_info: str | None = None
    crop_stage: str
    dosage: str
    dosage_unit: str
    application_method: str
    soil_considerations: str | None = None
    irrigation_considerations: str | None = None
    precautions: str | None = None
    source_reference: str | None = None
    is_verified: bool
    is_active: bool = True
    last_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def verification_status(self) -> str:
        """Clarify whether dosage and guidance have a verified agricultural source."""
        return "verified" if self.is_verified else "unverified"


class FertilizerRecommendationCreate(BaseModel):
    """Admin payload for creating a context-aware fertilizer recommendation."""

    fertilizer_id: uuid.UUID
    crop_stage: str = Field(..., min_length=2, max_length=100)
    soil_type: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=120)
    irrigation_method: str | None = Field(default=None, max_length=100)
    soil_test_required: bool = True
    guidance_notes: str = Field(..., min_length=10)
    dosage_guidance: str | None = Field(default=None, max_length=255)
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool = False
    is_active: bool = True


class FertilizerRecommendationUpdate(BaseModel):
    """Admin payload for updating a fertilizer recommendation."""

    model_config = ConfigDict(extra="forbid")

    crop_stage: str | None = Field(default=None, min_length=2, max_length=100)
    soil_type: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=120)
    irrigation_method: str | None = Field(default=None, max_length=100)
    soil_test_required: bool | None = None
    guidance_notes: str | None = Field(default=None, min_length=10)
    dosage_guidance: str | None = Field(default=None, max_length=255)
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool | None = None
    is_active: bool | None = None


class FertilizerRecommendationResponse(BaseModel):
    """Serialized context-aware fertilizer recommendation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fertilizer_id: uuid.UUID
    fertilizer_name: str | None = None
    crop_stage: str
    soil_type: str | None = None
    region: str | None = None
    irrigation_method: str | None = None
    soil_test_required: bool
    guidance_notes: str
    dosage_guidance: str | None = None
    source_reference: str | None = None
    is_verified: bool
    is_active: bool
    last_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def verification_status(self) -> str:
        """Clarify whether recommendation is verified."""
        return "verified" if self.is_verified else "not_verified"


class FertilizerRecommendationBundle(BaseModel):
    """Context-aware fertilizer guidance response explaining missing soil/farm inputs."""

    recommendation_status: str
    provided_context: dict[str, str | bool | None]
    missing_context: list[str]
    notice: str
    items: list[FertilizerRecommendationResponse]


class FertilizerRecommendationApiResponse(BaseModel):
    """Standard API envelope wrapping a single FertilizerRecommendationResponse."""

    success: bool = True
    message: str
    data: FertilizerRecommendationResponse


class FertilizerContextApiResponse(BaseModel):
    """Standard API envelope wrapping FertilizerRecommendationBundle."""

    success: bool = True
    message: str
    data: FertilizerRecommendationBundle


class FertilizerApiResponse(BaseModel):
    """Standard API envelope wrapping a single FertilizerResponse."""

    success: bool = True
    message: str
    data: FertilizerResponse


class FertilizerListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated fertilizers."""

    success: bool = True
    message: str
    data: PaginatedData[FertilizerResponse]

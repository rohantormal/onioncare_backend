"""Pydantic schemas for Onion Disease Treatment endpoints."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.common_schema import PaginatedData


class DiseaseTreatmentCreate(BaseModel):
    """Admin payload for creating a disease treatment record."""

    disease_id: uuid.UUID
    treatment_overview: str = Field(..., min_length=10)
    cultural_management: str | None = None
    sanitation_practices: str | None = None
    preventive_measures: str | None = None
    organic_management_options: str | None = None
    chemical_treatment_info: str | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool = False
    is_active: bool = True


class DiseaseTreatmentUpdate(BaseModel):
    """Admin payload for updating a disease treatment record."""

    model_config = ConfigDict(extra="forbid")

    treatment_overview: str | None = Field(default=None, min_length=10)
    cultural_management: str | None = None
    sanitation_practices: str | None = None
    preventive_measures: str | None = None
    organic_management_options: str | None = None
    chemical_treatment_info: str | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool | None = None
    is_active: bool | None = None


class DiseaseTreatmentResponse(BaseModel):
    """Serialized disease treatment record; chemical info is shown only when verified."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    disease_id: uuid.UUID
    disease_name: str | None = None
    treatment_overview: str
    cultural_management: str | None = None
    sanitation_practices: str | None = None
    preventive_measures: str | None = None
    organic_management_options: str | None = None
    chemical_treatment_info: str | None = None
    source_reference: str | None = None
    is_verified: bool
    is_active: bool
    last_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def verification_status(self) -> str:
        """Return explicit verification label."""
        return "verified" if self.is_verified else "not_verified"


class DiseaseTreatmentApiResponse(BaseModel):
    """Standard API envelope wrapping a single DiseaseTreatmentResponse."""

    success: bool = True
    message: str
    data: DiseaseTreatmentResponse


class DiseaseTreatmentListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated disease treatments."""

    success: bool = True
    message: str
    data: PaginatedData[DiseaseTreatmentResponse]

"""Pydantic schemas for Organic and Cultural Treatment endpoints."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.common_schema import PaginatedData


class OrganicTreatmentCreate(BaseModel):
    """Admin payload for creating an organic or cultural treatment entry."""

    disease_id: uuid.UUID | None = None
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(..., min_length=2, max_length=100)
    description: str = Field(..., min_length=10)
    application_steps: str | None = None
    precautions: str | None = None
    is_biological_product: bool = False
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool = False
    is_active: bool = True


class OrganicTreatmentUpdate(BaseModel):
    """Admin payload for updating an organic or cultural treatment entry."""

    model_config = ConfigDict(extra="forbid")

    disease_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=3, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, min_length=10)
    application_steps: str | None = None
    precautions: str | None = None
    is_biological_product: bool | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool | None = None
    is_active: bool | None = None


class OrganicTreatmentResponse(BaseModel):
    """Serialized organic or cultural treatment record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    disease_id: uuid.UUID | None = None
    disease_name: str | None = None
    title: str
    category: str
    description: str
    application_steps: str | None = None
    precautions: str | None = None
    is_biological_product: bool
    source_reference: str | None = None
    is_verified: bool
    is_active: bool
    last_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def verification_status(self) -> str:
        """Clarify whether organic or biological guidance is verified."""
        return "verified" if self.is_verified else "not_verified"


class OrganicTreatmentApiResponse(BaseModel):
    """Standard API envelope wrapping a single OrganicTreatmentResponse."""

    success: bool = True
    message: str
    data: OrganicTreatmentResponse


class OrganicTreatmentListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated organic treatments."""

    success: bool = True
    message: str
    data: PaginatedData[OrganicTreatmentResponse]

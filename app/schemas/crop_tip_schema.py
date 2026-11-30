"""Pydantic schemas for Healthy Crop Tips endpoints."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.common_schema import PaginatedData


class CropTipCreate(BaseModel):
    """Admin payload for creating a localized crop tip."""

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10)
    category: str = Field(..., min_length=2, max_length=100)
    language: Literal["English", "Marathi", "Hindi"] = "English"
    crop_stage: str | None = Field(default=None, max_length=100)
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool = False
    is_active: bool = True


class CropTipUpdate(BaseModel):
    """Admin payload for updating a crop tip."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=10)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    language: Literal["English", "Marathi", "Hindi"] | None = None
    crop_stage: str | None = Field(default=None, max_length=100)
    source_reference: str | None = Field(default=None, max_length=500)
    is_verified: bool | None = None
    is_active: bool | None = None


class CropTipResponse(BaseModel):
    """Serialized active crop tip entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    category: str
    language: Literal["English", "Marathi", "Hindi"]
    crop_stage: str | None = None
    source_reference: str | None = None
    is_verified: bool = False
    is_active: bool
    last_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def verification_status(self) -> str:
        """Clarify whether tip has a verified agricultural source."""
        return "verified" if self.is_verified else "not_verified"


class CropTipApiResponse(BaseModel):
    """Standard API envelope wrapping a single CropTipResponse."""

    success: bool = True
    message: str
    data: CropTipResponse


class CropTipListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated crop tips."""

    success: bool = True
    message: str
    data: PaginatedData[CropTipResponse]


class CropTipCategoriesApiResponse(BaseModel):
    """Standard API envelope wrapping distinct active crop tip categories."""

    success: bool = True
    message: str = "Crop tip categories retrieved successfully"
    data: list[str]

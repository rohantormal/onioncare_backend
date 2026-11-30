"""Pydantic schemas for Farm Management CRUD and Farm Statistics."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common_schema import PaginatedData


ALLOWED_AREA_UNITS = ("acre", "hectare", "guntha")


def _clean_optional_text(value: str | None) -> str | None:
    """Strip whitespace and convert blank strings to None."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_area_unit(value: str | None) -> str | None:
    """Normalize area unit to lowercase before Literal validation."""
    if value is None:
        return None
    return value.strip().lower()


class FarmCreate(BaseModel):
    """Request payload for creating a new farm parcel."""

    farm_name: str = Field(..., min_length=2, max_length=150, examples=["My Onion Farm"])
    location: str | None = Field(default=None, max_length=255, examples=["Shrirampur"])
    village: str | None = Field(default=None, max_length=120, examples=["Belapur"])
    district: str | None = Field(default=None, max_length=120, examples=["Ahilyanagar"])
    state: str | None = Field(default=None, max_length=120, examples=["Maharashtra"])
    area: float | None = Field(default=None, gt=0, examples=[2.5])
    area_unit: Literal["acre", "hectare", "guntha"] = Field(
        default="acre",
        examples=["acre"],
    )
    soil_type: str | None = Field(default=None, max_length=100, examples=["Black Soil"])

    @field_validator("farm_name")
    @classmethod
    def validate_farm_name(cls, value: str) -> str:
        """Ensure farm name is non-blank."""
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("Farm name must contain at least 2 characters.")
        return stripped

    @field_validator("location", "village", "district", "state", "soil_type")
    @classmethod
    def clean_text_fields(cls, value: str | None) -> str | None:
        """Trim optional text fields."""
        return _clean_optional_text(value)

    @field_validator("area_unit", mode="before")
    @classmethod
    def normalize_unit(cls, value: str) -> str:
        """Normalize area unit case."""
        if isinstance(value, str):
            return value.strip().lower()
        return value


class FarmUpdate(BaseModel):
    """Request payload for updating an existing farm parcel."""

    model_config = ConfigDict(extra="forbid")

    farm_name: str | None = Field(default=None, min_length=2, max_length=150)
    location: str | None = Field(default=None, max_length=255)
    village: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    area: float | None = Field(default=None, gt=0)
    area_unit: Literal["acre", "hectare", "guntha"] | None = None
    soil_type: str | None = Field(default=None, max_length=100)

    @field_validator("farm_name")
    @classmethod
    def validate_farm_name(cls, value: str | None) -> str | None:
        """Ensure provided farm name is non-blank."""
        if value is None:
            return None
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("Farm name must contain at least 2 characters.")
        return stripped

    @field_validator("location", "village", "district", "state", "soil_type")
    @classmethod
    def clean_text_fields(cls, value: str | None) -> str | None:
        """Trim optional text fields."""
        return _clean_optional_text(value)

    @field_validator("area_unit", mode="before")
    @classmethod
    def normalize_unit(cls, value: str | None) -> str | None:
        """Normalize area unit case."""
        return _normalize_area_unit(value)


class FarmResponse(BaseModel):
    """Serialized farm record returned by farm endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    farm_name: str
    location: str | None = None
    village: str | None = None
    district: str | None = None
    state: str | None = None
    area: float | None = None
    area_unit: str
    soil_type: str | None = None
    created_at: datetime
    updated_at: datetime


class FarmApiResponse(BaseModel):
    """Standard API envelope wrapping a single FarmResponse."""

    success: bool = True
    message: str
    data: FarmResponse


class FarmListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated farms."""

    success: bool = True
    message: str
    data: PaginatedData[FarmResponse]


class FarmDiseaseBreakdownItem(BaseModel):
    """Disease scan count breakdown for a farm."""

    disease_id: uuid.UUID | None = None
    disease_name: str
    slug: str | None = None
    count: int


class FarmStatisticsData(BaseModel):
    """Statistics summary for a single farm owned by the authenticated user."""

    farm_id: uuid.UUID
    farm_name: str
    area: float | None = None
    area_unit: str
    total_scans: int
    healthy_scans: int
    disease_detected_scans: int
    latest_scan_date: datetime | None = None
    statistics_available: bool = True
    disease_breakdown: list[FarmDiseaseBreakdownItem]


class FarmStatisticsApiResponse(BaseModel):
    """Standard API envelope wrapping FarmStatisticsData."""

    success: bool = True
    message: str = "Farm statistics retrieved successfully"
    data: FarmStatisticsData

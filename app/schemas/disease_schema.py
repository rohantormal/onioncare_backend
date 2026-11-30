"""Pydantic schemas for Onion Disease Library endpoints."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, computed_field

from app.schemas.common_schema import PaginatedData


class DiseaseResponse(BaseModel):
    """Serialized disease or healthy classification entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    scientific_name: str | None = None
    description: str
    symptoms: str
    causes: str | None = None
    prevention: str | None = None
    image_url: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def is_healthy(self) -> bool:
        """Identify the Healthy classification category separately from diseases."""
        return self.slug.lower() == "healthy"


class DiseaseApiResponse(BaseModel):
    """Standard API envelope wrapping a single DiseaseResponse."""

    success: bool = True
    message: str
    data: DiseaseResponse


class DiseaseListApiResponse(BaseModel):
    """Standard API envelope wrapping paginated diseases."""

    success: bool = True
    message: str
    data: PaginatedData[DiseaseResponse]

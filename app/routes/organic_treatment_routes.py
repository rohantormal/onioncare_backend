"""FastAPI routes for Organic and Cultural Onion Treatments."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.common_schema import PaginatedData, build_pagination_meta
from app.schemas.organic_treatment_schema import (
    OrganicTreatmentListApiResponse,
    OrganicTreatmentResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import organic_treatment_service


router = APIRouter(prefix="/treatments/organic", tags=["Organic Treatments"])


@router.get(
    "",
    response_model=OrganicTreatmentListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List organic and cultural onion management treatments",
)
def list_organic_treatments(
    category: str | None = Query(
        default=None,
        max_length=100,
        description="Filter by management category (e.g., Field Sanitation, Crop Rotation)",
    ),
    verified_only: bool = Query(
        default=False,
        description="When true, return only verified organic/biological treatments",
    ),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> OrganicTreatmentListApiResponse:
    """List active organic and cultural management guidance."""
    data = organic_treatment_service.list_organic_treatments(
        db=db,
        category=category,
        verified_only=verified_only,
        page=page,
        limit=limit,
    )
    return OrganicTreatmentListApiResponse(
        success=True,
        message="Organic treatments retrieved successfully",
        data=data,
    )


@router.get(
    "/{disease_id}",
    response_model=OrganicTreatmentListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get organic treatments for a specific disease",
    responses={
        404: {"model": ErrorResponse, "description": "Disease not found"},
        422: {"model": ErrorResponse, "description": "Invalid UUID"},
    },
)
def get_organic_treatments_for_disease(
    disease_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> OrganicTreatmentListApiResponse:
    """Return active organic and cultural treatments linked to a specific disease."""
    items = organic_treatment_service.get_organic_treatments_by_disease(
        db=db,
        disease_id=disease_id,
    )
    return OrganicTreatmentListApiResponse(
        success=True,
        message="Disease organic treatments retrieved successfully",
        data=PaginatedData[OrganicTreatmentResponse](
            items=items,
            pagination=build_pagination_meta(total=len(items), page=1, limit=max(len(items), 1)),
        ),
    )

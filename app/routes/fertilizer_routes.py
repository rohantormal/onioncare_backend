"""FastAPI routes for the Onion Fertilizer Guide."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.fertilizer_schema import (
    FertilizerApiResponse,
    FertilizerListApiResponse,
    FertilizerResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import fertilizer_service


router = APIRouter(prefix="/fertilizers", tags=["Fertilizers"])


@router.get(
    "",
    response_model=FertilizerListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List fertilizer guide entries",
)
def list_fertilizers(
    crop_stage: str | None = Query(
        default=None,
        max_length=100,
        description="Filter by onion crop stage (e.g., Basal, Vegetative, Bulb Development)",
    ),
    verified_only: bool = Query(
        default=False,
        description="When true, return only agriculturally verified entries",
    ),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> FertilizerListApiResponse:
    """Return paginated fertilizer recommendations with verification status and source reference."""
    data = fertilizer_service.list_fertilizers(
        db=db,
        crop_stage=crop_stage,
        verified_only=verified_only,
        page=page,
        limit=limit,
    )
    return FertilizerListApiResponse(
        success=True,
        message="Fertilizers retrieved successfully",
        data=data,
    )


@router.get(
    "/search",
    response_model=FertilizerListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Search fertilizers by name, type, or nutrients",
)
def search_fertilizers(
    q: str = Query(
        ...,
        min_length=1,
        max_length=100,
        description="Search term matched against fertilizer name, type, or nutrient composition",
    ),
    crop_stage: str | None = Query(
        default=None,
        max_length=100,
        description="Optional crop stage filter",
    ),
    verified_only: bool = Query(
        default=False,
        description="When true, return only agriculturally verified entries",
    ),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> FertilizerListApiResponse:
    """Search fertilizer guide records."""
    data = fertilizer_service.search_fertilizers(
        db=db,
        query=q,
        crop_stage=crop_stage,
        verified_only=verified_only,
        page=page,
        limit=limit,
    )
    return FertilizerListApiResponse(
        success=True,
        message="Fertilizer search completed successfully",
        data=data,
    )


@router.get(
    "/{fertilizer_id}",
    response_model=FertilizerApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get fertilizer details by ID",
    responses={
        404: {"model": ErrorResponse, "description": "Fertilizer not found"},
        422: {"model": ErrorResponse, "description": "Invalid UUID"},
    },
)
def get_fertilizer(
    fertilizer_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> FertilizerApiResponse:
    """Return details for a single fertilizer record."""
    fertilizer = fertilizer_service.get_fertilizer_by_id(
        db=db,
        fertilizer_id=fertilizer_id,
    )
    return FertilizerApiResponse(
        success=True,
        message="Fertilizer details retrieved successfully",
        data=FertilizerResponse.model_validate(fertilizer),
    )

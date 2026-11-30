"""FastAPI routes for Onion Disease Treatment guidance."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.common_schema import PaginatedData
from app.schemas.treatment_schema import (
    DiseaseTreatmentListApiResponse,
    DiseaseTreatmentResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import treatment_service


router = APIRouter(prefix="/treatments/diseases", tags=["Disease Treatments"])


@router.get(
    "",
    response_model=DiseaseTreatmentListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List active onion disease treatments",
)
def list_disease_treatments(
    verified_only: bool = Query(
        default=False,
        description="When true, return only agriculturally verified treatments",
    ),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> DiseaseTreatmentListApiResponse:
    """List active disease treatments; unverified chemical treatment info is masked."""
    data = treatment_service.list_disease_treatments(
        db=db,
        verified_only=verified_only,
        page=page,
        limit=limit,
    )
    return DiseaseTreatmentListApiResponse(
        success=True,
        message="Disease treatments retrieved successfully",
        data=data,
    )


@router.get(
    "/{disease_id}",
    response_model=DiseaseTreatmentListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get disease treatment details by Disease ID",
    responses={
        404: {"model": ErrorResponse, "description": "Disease not found"},
        422: {"model": ErrorResponse, "description": "Invalid UUID"},
    },
)
def get_disease_treatment(
    disease_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DiseaseTreatmentListApiResponse:
    """Return active treatment guidance for a particular disease (preventive note for Healthy)."""
    _, items, message = treatment_service.get_treatments_by_disease(
        db=db,
        disease_id=disease_id,
    )
    from app.schemas.common_schema import build_pagination_meta

    return DiseaseTreatmentListApiResponse(
        success=True,
        message=message,
        data=PaginatedData[DiseaseTreatmentResponse](
            items=items,
            pagination=build_pagination_meta(total=len(items), page=1, limit=max(len(items), 1)),
        ),
    )

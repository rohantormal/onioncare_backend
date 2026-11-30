"""FastAPI routes for verified Spray Recommendations."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.spray_schema import (
    SprayDiseaseBundleApiResponse,
    SprayRecommendationListApiResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import spray_service


router = APIRouter(prefix="/recommendations/sprays", tags=["Spray Recommendations"])


@router.get(
    "",
    response_model=SprayRecommendationListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List verified spray recommendations",
)
def list_verified_sprays(
    disease_id: uuid.UUID | None = Query(
        default=None,
        description="Optional disease UUID filter",
    ),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> SprayRecommendationListApiResponse:
    """Return strictly verified and active spray recommendations with agricultural sources."""
    data = spray_service.list_verified_sprays(
        db=db,
        disease_id=disease_id,
        page=page,
        limit=limit,
    )
    return SprayRecommendationListApiResponse(
        success=True,
        message="Verified spray recommendations retrieved successfully",
        data=data,
    )


@router.get(
    "/{disease_id}",
    response_model=SprayDiseaseBundleApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get verified spray recommendations for a specific disease",
    responses={
        404: {"model": ErrorResponse, "description": "Disease not found"},
        422: {"model": ErrorResponse, "description": "Invalid UUID"},
    },
)
def get_sprays_for_disease(
    disease_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> SprayDiseaseBundleApiResponse:
    """
    Return verified spray recommendations for a disease.

    Returns `recommendation_status='not_verified'` and empty items if no
    verified guidance exists.
    """
    bundle = spray_service.get_sprays_for_disease(db=db, disease_id=disease_id)
    return SprayDiseaseBundleApiResponse(
        success=True,
        message=bundle.notice,
        data=bundle,
    )

"""Protected FastAPI routes for Scan-based Recommendations, Fertilizer Guidance, and History."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.fertilizer_schema import FertilizerContextApiResponse
from app.schemas.recommendation_schema import (
    RecommendationHistoryListApiResponse,
    ScanRecommendationsApiResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import fertilizer_service, recommendation_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(tags=["Recommendations"])


@router.get(
    "/recommendations/fertilizers",
    response_model=FertilizerContextApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get context-aware fertilizer recommendations",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Farm not found"},
    },
)
def get_fertilizer_recommendations(
    crop_stage: str | None = Query(
        default=None,
        max_length=100,
        description="Onion crop stage (Basal, Transplanting, Vegetative, Bulb Development)",
    ),
    farm_id: uuid.UUID | None = Query(
        default=None,
        description="Optional owned farm UUID to read soil type and region",
    ),
    soil_type: str | None = Query(
        default=None,
        max_length=100,
        description="Soil type override",
    ),
    region: str | None = Query(
        default=None,
        max_length=120,
        description="District or state region",
    ),
    soil_test_available: bool = Query(
        default=False,
        description="Whether a recent soil NPK test report is available",
    ),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FertilizerContextApiResponse:
    """Return verified fertilizer recommendations based on crop stage, farm, and soil context."""
    bundle = fertilizer_service.get_context_fertilizer_recommendations(
        db=db,
        current_user=current_user,
        crop_stage=crop_stage,
        farm_id=farm_id,
        soil_type=soil_type,
        region=region,
        soil_test_available=soil_test_available,
    )
    return FertilizerContextApiResponse(
        success=True,
        message=bundle.notice,
        data=bundle,
    )


@router.get(
    "/recommendations/history",
    response_model=RecommendationHistoryListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's recommendation history",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
    },
)
def list_recommendation_history(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RecommendationHistoryListApiResponse:
    """Return paginated recommendation history strictly for the authenticated user."""
    data = recommendation_service.list_recommendation_history(
        db=db,
        current_user=current_user,
        page=page,
        limit=limit,
    )
    return RecommendationHistoryListApiResponse(
        success=True,
        message="Recommendation history retrieved successfully",
        data=data,
    )


@router.get(
    "/scans/{scan_id}/recommendations",
    response_model=ScanRecommendationsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get verified recommendations for an analyzed scan",
    responses={
        400: {"model": ErrorResponse, "description": "Scan analysis not completed"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Scan not found"},
    },
)
def get_scan_recommendations(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ScanRecommendationsApiResponse:
    """Match verified treatment, spray, organic, fertilizer, and tip guidance from a saved ScanResult."""
    data = recommendation_service.get_scan_recommendations(
        db=db,
        current_user=current_user,
        scan_id=scan_id,
    )
    return ScanRecommendationsApiResponse(
        success=True,
        message="Recommendations fetched successfully",
        data=data,
    )

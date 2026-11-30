"""Protected FastAPI routes for Farmer Analytics."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.analytics_schema import (
    AnalyticsDashboardApiResponse,
    ConfidenceAnalyticsApiResponse,
    DiseaseStatisticsApiResponse,
    FarmAnalyticsApiResponse,
    HealthDistributionApiResponse,
    MonthlyAnalyticsApiResponse,
    WeeklyAnalyticsApiResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import analytics_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid date range"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Farm not found"},
    },
)


@router.get(
    "/dashboard",
    response_model=AnalyticsDashboardApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get farmer analytics dashboard",
)
def get_dashboard_analytics(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    farm_id: uuid.UUID | None = Query(default=None, description="Optional owned farm UUID"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> AnalyticsDashboardApiResponse:
    """Return scan counts, disease highlights, farm count, and recent scans for the farmer."""
    data = analytics_service.get_dashboard_analytics(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    return AnalyticsDashboardApiResponse(data=data)


@router.get(
    "/diseases",
    response_model=DiseaseStatisticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get farmer disease detection statistics",
)
def get_disease_statistics(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    farm_id: uuid.UUID | None = Query(default=None, description="Optional owned farm UUID"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> DiseaseStatisticsApiResponse:
    """Return confirmed disease detection counts, percentages, and date-wise trends."""
    data = analytics_service.get_disease_statistics(
        db=db,
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    return DiseaseStatisticsApiResponse(data=data)


@router.get(
    "/farms/{farm_id}",
    response_model=FarmAnalyticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get farm-wise scan and disease analytics",
)
def get_farm_analytics(
    farm_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FarmAnalyticsApiResponse:
    """Return detailed scan statistics and disease distribution for an owned farm."""
    data = analytics_service.get_farm_analytics(
        db=db,
        current_user=current_user,
        farm_id=farm_id,
    )
    return FarmAnalyticsApiResponse(data=data)


@router.get(
    "/monthly",
    response_model=MonthlyAnalyticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get monthly scan analytics",
)
def get_monthly_analytics(
    year: int | None = Query(default=None, ge=2020, le=2100, description="Filter by UTC year"),
    farm_id: uuid.UUID | None = Query(default=None, description="Optional owned farm UUID"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MonthlyAnalyticsApiResponse:
    """Return PostgreSQL month-wise scan totals and disease counts."""
    data = analytics_service.get_monthly_analytics(
        db=db,
        user_id=current_user.id,
        year=year,
        farm_id=farm_id,
    )
    return MonthlyAnalyticsApiResponse(data=data)


@router.get(
    "/weekly",
    response_model=WeeklyAnalyticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get weekly scan analytics",
)
def get_weekly_analytics(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    farm_id: uuid.UUID | None = Query(default=None, description="Optional owned farm UUID"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> WeeklyAnalyticsApiResponse:
    """Return PostgreSQL ISO-week aggregated scan counts."""
    data = analytics_service.get_weekly_analytics(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    return WeeklyAnalyticsApiResponse(data=data)


@router.get(
    "/health-distribution",
    response_model=HealthDistributionApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get healthy vs diseased vs uncertain distribution",
)
def get_health_distribution(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    farm_id: uuid.UUID | None = Query(default=None, description="Optional owned farm UUID"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> HealthDistributionApiResponse:
    """Return healthy, diseased, and uncertain counts and percentages excluding failed scans."""
    data = analytics_service.get_health_distribution(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    return HealthDistributionApiResponse(data=data)


@router.get(
    "/confidence",
    response_model=ConfidenceAnalyticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get AI prediction confidence analytics",
)
def get_confidence_analytics(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    farm_id: uuid.UUID | None = Query(default=None, description="Optional owned farm UUID"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ConfidenceAnalyticsApiResponse:
    """Return average, min, max, and distribution of actual AI model confidence scores."""
    data = analytics_service.get_confidence_analytics(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    return ConfidenceAnalyticsApiResponse(data=data)

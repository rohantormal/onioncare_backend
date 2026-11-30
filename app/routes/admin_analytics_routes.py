"""Admin-protected FastAPI routes for platform-wide Analytics."""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.analytics_schema import (
    AdminPlatformDashboardApiResponse,
    AdminUsersAnalyticsApiResponse,
    DiseaseStatisticsApiResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import analytics_service
from app.utils.dependencies import require_roles


router = APIRouter(
    prefix="/admin/analytics",
    tags=["Admin Analytics"],
    dependencies=[Depends(require_roles("admin"))],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Admin role required"},
    },
)


@router.get(
    "/dashboard",
    response_model=AdminPlatformDashboardApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Admin: Get platform-wide analytics dashboard",
)
def get_admin_dashboard(
    db: Session = Depends(get_db),
) -> AdminPlatformDashboardApiResponse:
    """Return aggregate user, farm, scan, disease, and monthly trend analytics."""
    data = analytics_service.get_admin_platform_dashboard(db=db)
    return AdminPlatformDashboardApiResponse(data=data)


@router.get(
    "/diseases",
    response_model=DiseaseStatisticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Admin: Get platform-wide disease statistics",
)
def get_admin_disease_statistics(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
) -> DiseaseStatisticsApiResponse:
    """Return platform-wide confirmed disease statistics across all farmers."""
    data = analytics_service.get_disease_statistics(
        db=db,
        user_id=None,
        start_date=start_date,
        end_date=end_date,
        farm_id=None,
    )
    return DiseaseStatisticsApiResponse(data=data)


@router.get(
    "/users",
    response_model=AdminUsersAnalyticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Admin: Get platform-wide user activity analytics",
)
def get_admin_users_analytics(
    db: Session = Depends(get_db),
) -> AdminUsersAnalyticsApiResponse:
    """Return user role counts and per-user farm and scan summaries."""
    data = analytics_service.get_admin_users_analytics(db=db)
    return AdminUsersAnalyticsApiResponse(data=data)

"""Protected FastAPI route for the Farmer Dashboard."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.dashboard_schema import DashboardApiResponse
from app.schemas.user_schema import ErrorResponse
from app.services import dashboard_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "",
    response_model=DashboardApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get farmer dashboard summary and statistics",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Inactive user account"},
    },
)
def get_dashboard(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> DashboardApiResponse:
    """Return authenticated farmer profile summary, scan counts, recent scans, notifications, and crop tips."""
    data = dashboard_service.get_dashboard_data(db=db, current_user=current_user)
    return DashboardApiResponse(
        success=True,
        message="Dashboard data retrieved successfully",
        data=data,
    )

"""Protected FastAPI routes for Farm Management CRUD and statistics."""

from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth_schema import MessageResponse
from app.schemas.farm_schema import (
    FarmApiResponse,
    FarmCreate,
    FarmListApiResponse,
    FarmResponse,
    FarmStatisticsApiResponse,
    FarmUpdate,
)
from app.schemas.user_schema import ErrorResponse
from app.services import farm_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(prefix="/farms", tags=["Farms"])


@router.post(
    "",
    response_model=FarmApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new farm",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
)
def create_farm(
    payload: FarmCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FarmApiResponse:
    """Create a farm owned by the authenticated user."""
    farm = farm_service.create_farm(db=db, current_user=current_user, payload=payload)
    return FarmApiResponse(
        success=True,
        message="Farm created successfully",
        data=FarmResponse.model_validate(farm),
    )


@router.get(
    "",
    response_model=FarmListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's farms",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
    },
)
def list_farms(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    search: str | None = Query(
        default=None,
        max_length=150,
        description="Search by farm name, location, village, district, or state",
    ),
    sort_order: Literal["asc", "desc"] = Query(
        default="desc",
        description="Sort by created_at ascending or descending",
    ),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FarmListApiResponse:
    """List paginated farms belonging exclusively to the logged-in farmer."""
    data = farm_service.list_farms(
        db=db,
        current_user=current_user,
        page=page,
        limit=limit,
        search=search,
        sort_order=sort_order,
    )
    return FarmListApiResponse(
        success=True,
        message="Farms retrieved successfully",
        data=data,
    )


@router.get(
    "/{farm_id}",
    response_model=FarmApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get farm details by ID",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Farm not found"},
    },
)
def get_farm(
    farm_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FarmApiResponse:
    """Return details for a single farm owned by the authenticated user."""
    farm = farm_service.get_farm_by_id(
        db=db,
        current_user=current_user,
        farm_id=farm_id,
    )
    return FarmApiResponse(
        success=True,
        message="Farm retrieved successfully",
        data=FarmResponse.model_validate(farm),
    )


@router.put(
    "/{farm_id}",
    response_model=FarmApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Update an existing farm",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Farm not found"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
)
def update_farm(
    farm_id: uuid.UUID,
    payload: FarmUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FarmApiResponse:
    """Update permitted fields on an owned farm."""
    farm = farm_service.update_farm(
        db=db,
        current_user=current_user,
        farm_id=farm_id,
        payload=payload,
    )
    return FarmApiResponse(
        success=True,
        message="Farm updated successfully",
        data=FarmResponse.model_validate(farm),
    )


@router.delete(
    "/{farm_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a farm safely",
    responses={
        400: {"model": ErrorResponse, "description": "Farm is referenced by historical scans"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Farm not found"},
    },
)
def delete_farm(
    farm_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete an owned farm when no historical scans reference it."""
    farm_service.delete_farm(db=db, current_user=current_user, farm_id=farm_id)
    return MessageResponse(
        success=True,
        message="Farm deleted successfully",
        data=None,
    )


@router.get(
    "/{farm_id}/statistics",
    response_model=FarmStatisticsApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get scan and disease statistics for a farm",
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Farm not found"},
    },
)
def get_farm_statistics(
    farm_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FarmStatisticsApiResponse:
    """Return scan totals and disease breakdown for an owned farm."""
    stats = farm_service.get_farm_statistics(
        db=db,
        current_user=current_user,
        farm_id=farm_id,
    )
    return FarmStatisticsApiResponse(
        success=True,
        message="Farm statistics retrieved successfully",
        data=stats,
    )

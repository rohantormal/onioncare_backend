"""Protected FastAPI routes for Spray, Irrigation, Fertilizer, and Crop-Care Reminders."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth_schema import MessageResponse
from app.schemas.reminder_schema import (
    ReminderApiResponse,
    ReminderCreate,
    ReminderListApiResponse,
    ReminderResponse,
    ReminderUpdate,
)
from app.schemas.user_schema import ErrorResponse
from app.services import reminder_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(
    prefix="/reminders",
    tags=["Reminders"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid reminder request"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Resource not found"},
    },
)


@router.post(
    "",
    response_model=ReminderApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Schedule a spray, irrigation, fertilizer, or crop-care reminder",
)
def create_reminder(
    payload: ReminderCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReminderApiResponse:
    """Create a timezone-aware agricultural reminder for the authenticated user."""
    record = reminder_service.create_reminder(
        db=db, current_user=current_user, payload=payload
    )
    return ReminderApiResponse(
        success=True,
        message="Reminder scheduled successfully",
        data=ReminderResponse.model_validate(record),
    )


@router.get(
    "",
    response_model=ReminderListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's reminders",
)
def list_reminders(
    reminder_type: str | None = Query(default=None, description="Filter by reminder type"),
    status_filter: str | None = Query(default=None, alias="status", description="Filter by status"),
    farm_id: uuid.UUID | None = Query(default=None, description="Filter by owned farm UUID"),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReminderListApiResponse:
    """Return paginated reminders strictly for the authenticated user."""
    data = reminder_service.list_reminders(
        db=db,
        current_user=current_user,
        reminder_type=reminder_type,
        status_filter=status_filter,
        farm_id=farm_id,
        page=page,
        limit=limit,
    )
    return ReminderListApiResponse(data=data)


@router.get(
    "/{reminder_id}",
    response_model=ReminderApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get reminder details by ID",
)
def get_reminder(
    reminder_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReminderApiResponse:
    """Return details for a reminder owned by the authenticated user."""
    record = reminder_service.get_reminder_by_id(
        db=db, current_user=current_user, reminder_id=reminder_id
    )
    return ReminderApiResponse(
        success=True,
        message="Reminder retrieved successfully",
        data=ReminderResponse.model_validate(record),
    )


@router.put(
    "/{reminder_id}",
    response_model=ReminderApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a scheduled reminder",
)
def update_reminder(
    reminder_id: uuid.UUID,
    payload: ReminderUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReminderApiResponse:
    """Update an owned reminder's schedule, title, or repeat rule."""
    record = reminder_service.update_reminder(
        db=db, current_user=current_user, reminder_id=reminder_id, payload=payload
    )
    return ReminderApiResponse(
        success=True,
        message="Reminder updated successfully",
        data=ReminderResponse.model_validate(record),
    )


@router.patch(
    "/{reminder_id}/complete",
    response_model=ReminderApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark reminder as completed",
)
def complete_reminder(
    reminder_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReminderApiResponse:
    """Mark an owned reminder as completed."""
    record = reminder_service.complete_reminder(
        db=db, current_user=current_user, reminder_id=reminder_id
    )
    return ReminderApiResponse(
        success=True,
        message="Reminder marked as completed",
        data=ReminderResponse.model_validate(record),
    )


@router.patch(
    "/{reminder_id}/cancel",
    response_model=ReminderApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel a scheduled reminder",
)
def cancel_reminder(
    reminder_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReminderApiResponse:
    """Cancel an owned reminder."""
    record = reminder_service.cancel_reminder(
        db=db, current_user=current_user, reminder_id=reminder_id
    )
    return ReminderApiResponse(
        success=True,
        message="Reminder cancelled successfully",
        data=ReminderResponse.model_validate(record),
    )


@router.delete(
    "/{reminder_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete an owned reminder",
)
def delete_reminder(
    reminder_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete an owned reminder."""
    reminder_service.delete_reminder(
        db=db, current_user=current_user, reminder_id=reminder_id
    )
    return MessageResponse(success=True, message="Reminder deleted successfully")

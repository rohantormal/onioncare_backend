"""Protected FastAPI routes for Notifications, Device Tokens, and Preferences."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth_schema import MessageResponse
from app.schemas.device_token_schema import (
    DeviceTokenApiResponse,
    DeviceTokenListApiResponse,
    DeviceTokenRegisterRequest,
)
from app.schemas.notification_preference_schema import (
    NotificationPreferenceApiResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
)
from app.schemas.notification_schema import (
    NotificationApiResponse,
    NotificationListApiResponse,
    NotificationResponse,
    UnreadCountApiResponse,
    UnreadCountData,
)
from app.schemas.user_schema import ErrorResponse
from app.services import notification_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Resource not found"},
    },
)


# ----------------------------------------------------------------------
# Device Token Management
# ----------------------------------------------------------------------


@router.post(
    "/device-tokens",
    response_model=DeviceTokenApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register or refresh an FCM device token",
)
def register_device_token(
    payload: DeviceTokenRegisterRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> DeviceTokenApiResponse:
    """Register a device token for push notifications for the authenticated user."""
    data = notification_service.register_device_token(
        db=db, current_user=current_user, payload=payload
    )
    return DeviceTokenApiResponse(
        success=True,
        message="Device token registered successfully",
        data=data,
    )


@router.get(
    "/device-tokens",
    response_model=DeviceTokenListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's registered devices",
)
def list_device_tokens(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> DeviceTokenListApiResponse:
    """Return masked device token previews for the authenticated user."""
    data = notification_service.list_device_tokens(db=db, current_user=current_user)
    return DeviceTokenListApiResponse(data=data)


@router.delete(
    "/device-tokens/{token_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Deactivate a registered device token",
)
def delete_device_token(
    token_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Deactivate an owned device token."""
    notification_service.deactivate_device_token(
        db=db, current_user=current_user, token_id=token_id
    )
    return MessageResponse(success=True, message="Device token deactivated successfully")


# ----------------------------------------------------------------------
# Notification Preferences & Static Routes (before /{notification_id})
# ----------------------------------------------------------------------


@router.get(
    "/unread-count",
    response_model=UnreadCountApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get unread notification count",
)
def get_unread_count(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> UnreadCountApiResponse:
    """Return unread notification count for the authenticated user."""
    count = notification_service.get_unread_count(db=db, current_user=current_user)
    return UnreadCountApiResponse(data=UnreadCountData(unread_count=count))


@router.get(
    "/preferences",
    response_model=NotificationPreferenceApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get notification preferences",
)
def get_preferences(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> NotificationPreferenceApiResponse:
    """Return or initialize notification preferences for the authenticated user."""
    pref = notification_service.get_user_preferences(db=db, current_user=current_user)
    return NotificationPreferenceApiResponse(
        success=True,
        message="Notification preferences retrieved successfully",
        data=NotificationPreferenceResponse.model_validate(pref),
    )


@router.put(
    "/preferences",
    response_model=NotificationPreferenceApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Update notification preferences",
)
def update_preferences(
    payload: NotificationPreferenceUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> NotificationPreferenceApiResponse:
    """Update push, category toggles, language, quiet hours, and timezone."""
    pref = notification_service.update_user_preferences(
        db=db, current_user=current_user, payload=payload
    )
    return NotificationPreferenceApiResponse(
        success=True,
        message="Notification preferences updated successfully",
        data=NotificationPreferenceResponse.model_validate(pref),
    )


@router.patch(
    "/read-all",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark all notifications as read",
)
def mark_all_read(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Mark all unread notifications for the authenticated user as read."""
    updated = notification_service.mark_all_notifications_read(
        db=db, current_user=current_user
    )
    return MessageResponse(
        success=True,
        message=f"Marked {updated} notification(s) as read",
    )


# ----------------------------------------------------------------------
# Notification History & Item Actions
# ----------------------------------------------------------------------


@router.get(
    "",
    response_model=NotificationListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's notifications",
)
def list_notifications(
    is_read: bool | None = Query(default=None, description="Filter by read status"),
    notification_type: str | None = Query(default=None, description="Filter by type"),
    start_date: date | None = Query(default=None, description="Inclusive start date"),
    end_date: date | None = Query(default=None, description="Inclusive end date"),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> NotificationListApiResponse:
    """Return paginated notifications strictly for the authenticated user."""
    data = notification_service.list_notifications(
        db=db,
        current_user=current_user,
        is_read=is_read,
        notification_type=notification_type,
        start_date=start_date,
        end_date=end_date,
        page=page,
        limit=limit,
    )
    return NotificationListApiResponse(data=data)


@router.get(
    "/{notification_id}",
    response_model=NotificationApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get notification details",
)
def get_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> NotificationApiResponse:
    """Return details for an owned notification."""
    record = notification_service.get_notification_by_id(
        db=db, current_user=current_user, notification_id=notification_id
    )
    return NotificationApiResponse(
        success=True,
        message="Notification retrieved successfully",
        data=NotificationResponse.model_validate(record),
    )


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark one notification as read",
)
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> NotificationApiResponse:
    """Mark an owned notification as read."""
    record = notification_service.mark_notification_read(
        db=db, current_user=current_user, notification_id=notification_id
    )
    return NotificationApiResponse(
        success=True,
        message="Notification marked as read",
        data=NotificationResponse.model_validate(record),
    )


@router.delete(
    "/{notification_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete an owned notification",
)
def delete_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete a notification belonging to the authenticated user."""
    notification_service.delete_notification(
        db=db, current_user=current_user, notification_id=notification_id
    )
    return MessageResponse(success=True, message="Notification deleted successfully")

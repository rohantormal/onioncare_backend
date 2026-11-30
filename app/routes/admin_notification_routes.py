"""Admin-protected FastAPI routes for Notification Dispatch and Delivery Logs."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.notification_schema import (
    AdminCreateNotificationRequest,
    NotificationApiResponse,
    NotificationDeliveryLogListApiResponse,
    NotificationListApiResponse,
    NotificationResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import notification_service
from app.utils.dependencies import require_roles


router = APIRouter(
    prefix="/admin/notifications",
    tags=["Admin Notifications"],
    dependencies=[Depends(require_roles("admin"))],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Admin role required"},
        404: {"model": ErrorResponse, "description": "Resource not found"},
    },
)


@router.post(
    "",
    response_model=NotificationApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Send an authorized notification to a user",
)
def admin_send_notification(
    payload: AdminCreateNotificationRequest,
    db: Session = Depends(get_db),
) -> NotificationApiResponse:
    """Create and optionally push-deliver a notification to a specific user."""
    record = notification_service.admin_send_notification(db=db, payload=payload)
    return NotificationApiResponse(
        success=True,
        message="Notification created successfully",
        data=NotificationResponse.model_validate(record),
    )


@router.get(
    "",
    response_model=NotificationListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Admin: List platform notifications",
)
def admin_list_notifications(
    user_id: uuid.UUID | None = Query(default=None, description="Filter by user UUID"),
    notification_type: str | None = Query(default=None, description="Filter by type"),
    status_filter: str | None = Query(default=None, alias="status", description="Filter by status"),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> NotificationListApiResponse:
    """Return paginated notifications across users for administrators."""
    data = notification_service.admin_list_notifications(
        db=db,
        user_id=user_id,
        notification_type=notification_type,
        status_filter=status_filter,
        page=page,
        limit=limit,
    )
    return NotificationListApiResponse(data=data)


@router.get(
    "/delivery-logs",
    response_model=NotificationDeliveryLogListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Admin: View push delivery logs and errors",
)
def admin_list_delivery_logs(
    delivery_status: str | None = Query(default=None, description="Filter by delivery status"),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> NotificationDeliveryLogListApiResponse:
    """Return paginated push notification delivery attempts and error codes."""
    data = notification_service.admin_list_delivery_logs(
        db=db,
        delivery_status=delivery_status,
        page=page,
        limit=limit,
    )
    return NotificationDeliveryLogListApiResponse(data=data)

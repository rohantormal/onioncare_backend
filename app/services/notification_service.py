"""Business logic for Device Tokens, Notifications, Preferences, Scan Alerts, and Admin APIs."""

from datetime import date, datetime, timezone
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.device_token import DeviceToken
from app.models.notification import Notification
from app.models.notification_delivery_log import NotificationDeliveryLog
from app.models.notification_preference import NotificationPreference
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.user import User
from app.schemas.common_schema import PaginatedData
from app.schemas.device_token_schema import (
    DeviceTokenRegisterRequest,
    DeviceTokenResponse,
)
from app.schemas.notification_preference_schema import NotificationPreferenceUpdate
from app.schemas.notification_schema import (
    AdminCreateNotificationRequest,
    NotificationDeliveryLogResponse,
    NotificationResponse,
)
from app.services.push_notification_service import (
    dispatch_push_for_notification,
    get_or_create_preferences,
    is_notification_type_enabled,
)
from app.utils.exceptions import NotFoundError
from app.utils.notification_translations import get_scan_completed_message
from app.utils.pagination import paginate_select
from app.utils.report_helpers import (
    INVALID_OR_FAILED_PREDICTION_STATUSES,
    VALID_PREDICTION_STATUSES,
    validate_and_resolve_date_bounds,
)


settings = get_settings()


def _mask_token(raw_token: str) -> str:
    """Return a privacy-safe preview hiding the sensitive FCM token prefix."""
    if len(raw_token) <= 6:
        return "***"
    return f"...{raw_token[-6:]}"


def serialize_device_token(token: DeviceToken) -> DeviceTokenResponse:
    """Serialize DeviceToken without exposing the full registration token."""
    return DeviceTokenResponse(
        id=token.id,
        platform=token.platform,
        token_preview=_mask_token(token.device_token),
        is_active=token.is_active,
        last_used_at=token.last_used_at,
        created_at=token.created_at,
        updated_at=token.updated_at,
    )


def register_device_token(
    db: Session,
    current_user: User,
    payload: DeviceTokenRegisterRequest,
) -> DeviceTokenResponse:
    """Register or safely reassign/reactivate a device token for the authenticated user."""
    existing = db.scalar(
        select(DeviceToken).where(DeviceToken.device_token == payload.device_token)
    )
    now = datetime.now(timezone.utc)
    if existing is not None:
        existing.user_id = current_user.id
        existing.platform = payload.platform
        existing.is_active = True
        existing.last_used_at = now
        db.commit()
        db.refresh(existing)
        return serialize_device_token(existing)

    record = DeviceToken(
        user_id=current_user.id,
        device_token=payload.device_token,
        platform=payload.platform,
        is_active=True,
        last_used_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return serialize_device_token(record)


def list_device_tokens(
    db: Session,
    current_user: User,
) -> list[DeviceTokenResponse]:
    """List registered devices strictly for the authenticated user."""
    rows = list(
        db.scalars(
            select(DeviceToken)
            .where(DeviceToken.user_id == current_user.id)
            .order_by(DeviceToken.created_at.desc())
        ).all()
    )
    return [serialize_device_token(item) for item in rows]


def deactivate_device_token(
    db: Session,
    current_user: User,
    token_id: uuid.UUID,
) -> None:
    """Deactivate a device token owned by the authenticated user."""
    record = db.scalar(
        select(DeviceToken).where(
            DeviceToken.id == token_id,
            DeviceToken.user_id == current_user.id,
        )
    )
    if record is None:
        raise NotFoundError(
            message="Device token not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    record.is_active = False
    db.commit()


def list_notifications(
    db: Session,
    current_user: User,
    is_read: bool | None = None,
    notification_type: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[NotificationResponse]:
    """List paginated notifications belonging exclusively to the authenticated user."""
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    stmt = select(Notification).where(Notification.user_id == current_user.id)

    if is_read is not None:
        stmt = stmt.where(Notification.is_read.is_(is_read))
    if notification_type and notification_type.strip():
        stmt = stmt.where(Notification.notification_type == notification_type.strip())
    if start_dt is not None:
        stmt = stmt.where(Notification.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Notification.created_at < end_dt)

    stmt = stmt.order_by(Notification.created_at.desc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[NotificationResponse](
        items=[NotificationResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def _get_owned_notification(
    db: Session,
    user_id: uuid.UUID,
    notification_id: uuid.UUID,
) -> Notification:
    """Fetch a notification owned by `user_id` or raise 404 RESOURCE_NOT_FOUND."""
    record = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    )
    if record is None:
        raise NotFoundError(
            message="Notification not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return record


def get_notification_by_id(
    db: Session,
    current_user: User,
    notification_id: uuid.UUID,
) -> Notification:
    """Return a single owned notification."""
    return _get_owned_notification(db, current_user.id, notification_id)


def mark_notification_read(
    db: Session,
    current_user: User,
    notification_id: uuid.UUID,
) -> Notification:
    """Mark one owned notification as read with UTC timestamp."""
    record = _get_owned_notification(db, current_user.id, notification_id)
    if not record.is_read:
        record.is_read = True
        record.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(record)
    return record


def mark_all_notifications_read(db: Session, current_user: User) -> int:
    """Mark all unread notifications for the user as read and return updated count."""
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, read_at=now)
    )
    db.commit()
    return int(result.rowcount or 0)


def delete_notification(
    db: Session,
    current_user: User,
    notification_id: uuid.UUID,
) -> None:
    """Delete an owned notification."""
    record = _get_owned_notification(db, current_user.id, notification_id)
    db.delete(record)
    db.commit()


def get_unread_count(db: Session, current_user: User) -> int:
    """Return unread notification count strictly for the authenticated user."""
    return int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == current_user.id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )


def get_user_preferences(
    db: Session,
    current_user: User,
) -> NotificationPreference:
    """Return or initialize notification preferences for the authenticated user."""
    pref = get_or_create_preferences(
        db=db,
        user_id=current_user.id,
        default_language=current_user.preferred_language,
    )
    db.commit()
    db.refresh(pref)
    return pref


def update_user_preferences(
    db: Session,
    current_user: User,
    payload: NotificationPreferenceUpdate,
) -> NotificationPreference:
    """Update notification preferences strictly for the authenticated user."""
    pref = get_or_create_preferences(
        db=db,
        user_id=current_user.id,
        default_language=current_user.preferred_language,
    )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(pref, field, value)
    db.commit()
    db.refresh(pref)
    return pref


def create_scan_notification(
    db: Session,
    user: User,
    scan: Scan,
    scan_result: ScanResult | None,
) -> Notification | None:
    """
    Create a localized notification from an actual completed Scan and ScanResult.

    - Suppresses notifications completely for failed scans or invalid/failed results.
    - Suppresses definitive disease alerts when prediction is uncertain/low-confidence.
    - Respects user notification preferences.
    - Never includes internal filesystem image paths.
    """
    if scan.status != "completed" or scan_result is None:
        return None
    if scan_result.prediction_status in INVALID_OR_FAILED_PREDICTION_STATUSES:
        return None

    pref = get_or_create_preferences(db, user.id, user.preferred_language)
    lang = pref.preferred_language or user.preferred_language

    is_uncertain = (
        scan_result.disease is None
        or scan_result.prediction_status not in VALID_PREDICTION_STATUSES
        or scan_result.confidence_score < settings.AI_CONFIDENCE_THRESHOLD
    )

    if is_uncertain:
        notif_type = "scan_completed"
        title, message = get_scan_completed_message(language=lang, is_uncertain=True)
    elif scan_result.disease.slug.lower() == "healthy":
        notif_type = "scan_completed"
        title, message = get_scan_completed_message(
            language=lang,
            disease_name=scan_result.disease.name,
            is_healthy=True,
        )
    else:
        notif_type = "disease_alert"
        if not is_notification_type_enabled(pref, notif_type):
            return None
        title, message = get_scan_completed_message(
            language=lang,
            disease_name=scan_result.disease.name,
            is_healthy=False,
        )

    notification = Notification(
        user_id=user.id,
        title=title,
        message=message,
        notification_type=notif_type,
        related_scan_id=scan.id,
        related_farm_id=scan.farm_id,
        status="pending",
        language=lang,
    )
    db.add(notification)
    db.flush()

    dispatch_push_for_notification(
        db=db,
        notification=notification,
        extra_data={"scan_id": str(scan.id)},
    )
    db.commit()
    db.refresh(notification)
    return notification


def admin_send_notification(
    db: Session,
    payload: AdminCreateNotificationRequest,
) -> Notification:
    """Admin-only creation and optional push dispatch of a targeted notification."""
    target_user = db.get(User, payload.user_id)
    if target_user is None:
        raise NotFoundError(
            message="Target user not found",
            error_code="RESOURCE_NOT_FOUND",
        )

    notification = Notification(
        user_id=target_user.id,
        title=payload.title,
        message=payload.message,
        notification_type=payload.notification_type,
        status="pending",
        language=payload.language,
    )
    db.add(notification)
    db.flush()

    if payload.send_push:
        dispatch_push_for_notification(db=db, notification=notification)

    db.commit()
    db.refresh(notification)
    return notification


def admin_list_notifications(
    db: Session,
    user_id: uuid.UUID | None = None,
    notification_type: str | None = None,
    status_filter: str | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[NotificationResponse]:
    """Admin-only paginated listing of platform notifications."""
    stmt = select(Notification)
    if user_id is not None:
        stmt = stmt.where(Notification.user_id == user_id)
    if notification_type and notification_type.strip():
        stmt = stmt.where(Notification.notification_type == notification_type.strip())
    if status_filter and status_filter.strip():
        stmt = stmt.where(Notification.status == status_filter.strip())

    stmt = stmt.order_by(Notification.created_at.desc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[NotificationResponse](
        items=[NotificationResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def admin_list_delivery_logs(
    db: Session,
    delivery_status: str | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[NotificationDeliveryLogResponse]:
    """Admin-only listing of push notification delivery attempts and errors."""
    stmt = select(NotificationDeliveryLog)
    if delivery_status and delivery_status.strip():
        stmt = stmt.where(
            NotificationDeliveryLog.delivery_status == delivery_status.strip()
        )
    stmt = stmt.order_by(NotificationDeliveryLog.attempted_at.desc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[NotificationDeliveryLogResponse](
        items=[NotificationDeliveryLogResponse.model_validate(item) for item in items],
        pagination=pagination,
    )

"""Push notification orchestration respecting user preferences, quiet hours, and logging."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.device_token import DeviceToken
from app.models.notification import Notification
from app.models.notification_delivery_log import NotificationDeliveryLog
from app.models.notification_preference import NotificationPreference
from app.services import firebase_service
from app.utils.timezone_utils import is_within_quiet_hours


settings = get_settings()

PREFERENCE_FIELD_BY_TYPE = {
    "disease_alert": "disease_alerts_enabled",
    "spray_reminder": "spray_reminders_enabled",
    "irrigation_reminder": "irrigation_reminders_enabled",
    "fertilizer_reminder": "fertilizer_reminders_enabled",
    "crop_tip": "crop_tips_enabled",
    "report_ready": "report_notifications_enabled",
}


def get_or_create_preferences(
    db: Session,
    user_id: uuid.UUID,
    default_language: str | None = None,
) -> NotificationPreference:
    """Fetch user notification preferences or initialize defaults safely."""
    pref = db.scalar(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    )
    if pref is None:
        pref = NotificationPreference(
            user_id=user_id,
            preferred_language=default_language or settings.NOTIFICATION_DEFAULT_LANGUAGE,
            timezone=settings.NOTIFICATION_TIMEZONE,
        )
        db.add(pref)
        db.flush()
    return pref


def is_notification_type_enabled(
    pref: NotificationPreference,
    notification_type: str,
) -> bool:
    """Check whether the user allows a given notification category."""
    field = PREFERENCE_FIELD_BY_TYPE.get(notification_type)
    if field is None:
        return True
    return bool(getattr(pref, field, True))


def dispatch_push_for_notification(
    db: Session,
    notification: Notification,
    extra_data: dict[str, str] | None = None,
) -> str:
    """
    Dispatch push notification to the user's active devices if enabled and outside quiet hours.

    Records every attempt in `notification_delivery_logs` and deactivates
    invalid/unregistered device tokens.
    """
    now = datetime.now(timezone.utc)
    pref = get_or_create_preferences(db, notification.user_id, notification.language)

    if not pref.push_enabled or not is_notification_type_enabled(
        pref, notification.notification_type
    ):
        db.add(
            NotificationDeliveryLog(
                notification_id=notification.id,
                provider="fcm",
                delivery_status="skipped_preference",
            )
        )
        return "skipped_preference"

    if is_within_quiet_hours(
        now_utc=now,
        tz_name=pref.timezone,
        quiet_start=pref.quiet_hours_start,
        quiet_end=pref.quiet_hours_end,
    ):
        db.add(
            NotificationDeliveryLog(
                notification_id=notification.id,
                provider="fcm",
                delivery_status="skipped_quiet_hours",
            )
        )
        return "skipped_quiet_hours"

    tokens = list(
        db.scalars(
            select(DeviceToken).where(
                DeviceToken.user_id == notification.user_id,
                DeviceToken.is_active.is_(True),
            )
        ).all()
    )
    if not tokens:
        db.add(
            NotificationDeliveryLog(
                notification_id=notification.id,
                provider="fcm",
                delivery_status="no_active_devices",
            )
        )
        return "no_active_devices"

    payload_data = {
        "notification_id": str(notification.id),
        "notification_type": notification.notification_type,
    }
    if extra_data:
        payload_data.update(extra_data)

    any_sent = False
    last_status = "failed"
    for token_rec in tokens:
        result = firebase_service.send_fcm_message(
            device_token=token_rec.device_token,
            title=notification.title,
            body=notification.message,
            data=payload_data,
        )
        last_status = result.status

        if result.status == "invalid_token":
            token_rec.is_active = False
        elif result.status == "sent":
            any_sent = True
            token_rec.last_used_at = now

        db.add(
            NotificationDeliveryLog(
                notification_id=notification.id,
                device_token_id=token_rec.id,
                provider="fcm",
                delivery_status=result.status,
                provider_message_id=result.provider_message_id,
                error_code=result.error_code,
            )
        )

    if any_sent:
        notification.status = "sent"
        notification.sent_at = now
        return "sent"

    if last_status == "not_configured":
        return "not_configured"

    notification.status = "failed"
    return last_status

"""Idempotent reminder worker with atomic locking and duplicate-send prevention."""

from datetime import datetime, timezone
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models.notification import Notification
from app.models.reminder import Reminder
from app.services.push_notification_service import (
    dispatch_push_for_notification,
    get_or_create_preferences,
)
from app.utils.notification_translations import get_reminder_notification_text
from app.utils.timezone_utils import compute_next_occurrence


logger = logging.getLogger("onioncare.reminder_worker")
settings = get_settings()

REMINDER_TO_NOTIFICATION_TYPE = {
    "spray_reminder": "spray_reminder",
    "irrigation_reminder": "irrigation_reminder",
    "fertilizer_reminder": "fertilizer_reminder",
    "crop_tip": "crop_tip",
    "crop_inspection": "general",
    "field_sanitation": "general",
    "weed_management": "general",
    "harvest_preparation": "general",
}


def process_due_reminders(
    db: Session,
    now: datetime | None = None,
) -> dict[str, int]:
    """
    Process due reminders safely using `FOR UPDATE SKIP LOCKED` and occurrence deduplication.

    Prevents duplicate notifications if multiple workers run or after restart recovery.
    """
    current_utc = now or datetime.now(timezone.utc)
    due_reminders = list(
        db.scalars(
            select(Reminder)
            .options(selectinload(Reminder.user))
            .where(
                Reminder.status == "scheduled",
                Reminder.scheduled_at <= current_utc,
            )
            .order_by(Reminder.scheduled_at.asc())
            .with_for_update(of=Reminder, skip_locked=True)
        ).all()
    )

    stats = {"processed": 0, "sent": 0, "skipped_duplicate": 0, "failed": 0}

    for reminder in due_reminders:
        occurrence_at = reminder.scheduled_at
        stats["processed"] += 1

        try:
            existing = db.scalar(
                select(Notification.id).where(
                    Notification.related_reminder_id == reminder.id,
                    Notification.scheduled_at == occurrence_at,
                )
            )
            if existing is not None:
                stats["skipped_duplicate"] += 1
                if reminder.repeat_rule:
                    reminder.scheduled_at = compute_next_occurrence(
                        occurrence_at, reminder.repeat_rule
                    )
                    reminder.status = "scheduled"
                else:
                    reminder.status = "sent"
                continue

            reminder.status = "processing"
            pref = get_or_create_preferences(
                db,
                reminder.user_id,
                reminder.user.preferred_language if reminder.user else "English",
            )
            lang = pref.preferred_language
            notif_type = REMINDER_TO_NOTIFICATION_TYPE.get(
                reminder.reminder_type, "general"
            )
            title, message = get_reminder_notification_text(
                language=lang,
                reminder_type=reminder.reminder_type,
                title=reminder.title,
                description=reminder.description,
            )

            notification = Notification(
                user_id=reminder.user_id,
                title=title,
                message=message,
                notification_type=notif_type,
                related_farm_id=reminder.farm_id,
                related_reminder_id=reminder.id,
                scheduled_at=occurrence_at,
                status="pending",
                language=lang,
            )
            db.add(notification)
            db.flush()

            dispatch_push_for_notification(
                db=db,
                notification=notification,
                extra_data={"reminder_id": str(reminder.id)},
            )

            reminder.last_sent_at = current_utc
            reminder.last_error = None
            if reminder.repeat_rule:
                reminder.scheduled_at = compute_next_occurrence(
                    occurrence_at, reminder.repeat_rule
                )
                reminder.status = "scheduled"
            else:
                reminder.status = "sent"
            stats["sent"] += 1
        except Exception as exc:
            logger.warning(
                "Reminder processing failed for id=%s: %s",
                reminder.id,
                exc.__class__.__name__,
            )
            reminder.retry_count += 1
            reminder.last_error = exc.__class__.__name__
            if reminder.retry_count >= settings.NOTIFICATION_MAX_RETRIES:
                reminder.status = "failed"
            else:
                reminder.status = "scheduled"
            stats["failed"] += 1

    db.commit()
    return stats

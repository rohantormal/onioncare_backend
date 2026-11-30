"""Business logic for Spray, Irrigation, Fertilizer, and Crop-Care Reminders."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.disease import Disease
from app.models.fertilizer import Fertilizer
from app.models.spray_recommendation import SprayRecommendation
from app.models.reminder import Reminder
from app.models.user import User
from app.schemas.common_schema import PaginatedData
from app.schemas.reminder_schema import ReminderCreate, ReminderResponse, ReminderUpdate
from app.utils.exceptions import BadRequestError, NotFoundError
from app.utils.pagination import paginate_select
from app.utils.report_helpers import verify_owned_farm_if_provided
from app.utils.timezone_utils import to_utc_datetime


def _get_owned_reminder(
    db: Session,
    user_id: uuid.UUID,
    reminder_id: uuid.UUID,
) -> Reminder:
    """Fetch a reminder owned by `user_id` or raise 404 RESOURCE_NOT_FOUND."""
    record = db.scalar(
        select(Reminder).where(
            Reminder.id == reminder_id,
            Reminder.user_id == user_id,
        )
    )
    if record is None:
        raise NotFoundError(
            message="Reminder not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return record


def create_reminder(
    db: Session,
    current_user: User,
    payload: ReminderCreate,
) -> Reminder:
    """
    Create a timezone-aware agricultural reminder.

    - Spray reminders linked to a `spray_recommendation_id` require the spray
      entry to be active and verified with a source reference.
    - Fertilizer reminders linked to a `fertilizer_id` attach source and
      verification status transparently.
    """
    verify_owned_farm_if_provided(db, current_user.id, payload.farm_id)

    if payload.disease_id is not None:
        disease = db.get(Disease, payload.disease_id)
        if disease is None:
            raise NotFoundError(message="Disease not found", error_code="RESOURCE_NOT_FOUND")

    source_ref: str | None = None
    verification_status = "user_configured"

    if payload.spray_recommendation_id is not None:
        spray = db.get(SprayRecommendation, payload.spray_recommendation_id)
        if spray is None or not spray.is_active:
            raise NotFoundError(
                message="Spray recommendation not found",
                error_code="RESOURCE_NOT_FOUND",
            )
        if not spray.is_verified or not spray.source_reference:
            raise BadRequestError(
                message="Cannot schedule a spray reminder from an unverified chemical recommendation.",
                error_code="UNVERIFIED_SPRAY_RECOMMENDATION",
            )
        source_ref = spray.source_reference
        verification_status = "verified"

    if payload.fertilizer_id is not None:
        fert = db.get(Fertilizer, payload.fertilizer_id)
        if fert is None or not fert.is_active:
            raise NotFoundError(
                message="Fertilizer record not found",
                error_code="RESOURCE_NOT_FOUND",
            )
        source_ref = fert.source_reference
        verification_status = "verified" if fert.is_verified else "not_verified"

    utc_scheduled = to_utc_datetime(payload.scheduled_at, payload.timezone)

    reminder = Reminder(
        user_id=current_user.id,
        farm_id=payload.farm_id,
        disease_id=payload.disease_id,
        spray_recommendation_id=payload.spray_recommendation_id,
        fertilizer_id=payload.fertilizer_id,
        title=payload.title,
        description=payload.description,
        reminder_type=payload.reminder_type,
        scheduled_at=utc_scheduled,
        timezone=payload.timezone,
        status="scheduled",
        repeat_rule=payload.repeat_rule,
        is_user_configured=True,
        source_reference=source_ref,
        verification_status=verification_status,
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return reminder


def list_reminders(
    db: Session,
    current_user: User,
    reminder_type: str | None = None,
    status_filter: str | None = None,
    farm_id: uuid.UUID | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[ReminderResponse]:
    """List paginated reminders strictly for the authenticated user."""
    stmt = select(Reminder).where(Reminder.user_id == current_user.id)

    if reminder_type and reminder_type.strip():
        stmt = stmt.where(Reminder.reminder_type == reminder_type.strip())
    if status_filter and status_filter.strip():
        stmt = stmt.where(Reminder.status == status_filter.strip())
    if farm_id is not None:
        stmt = stmt.where(Reminder.farm_id == farm_id)

    stmt = stmt.order_by(Reminder.scheduled_at.asc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[ReminderResponse](
        items=[ReminderResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def get_reminder_by_id(
    db: Session,
    current_user: User,
    reminder_id: uuid.UUID,
) -> Reminder:
    """Return a single reminder owned by the authenticated user."""
    return _get_owned_reminder(db, current_user.id, reminder_id)


def update_reminder(
    db: Session,
    current_user: User,
    reminder_id: uuid.UUID,
    payload: ReminderUpdate,
) -> Reminder:
    """Update an owned reminder (cannot edit cancelled reminders)."""
    reminder = _get_owned_reminder(db, current_user.id, reminder_id)
    if reminder.status == "cancelled":
        raise BadRequestError(
            message="Cancelled reminders cannot be edited.",
            error_code="REMINDER_CANCELLED",
        )

    data = payload.model_dump(exclude_unset=True)
    if "farm_id" in data:
        verify_owned_farm_if_provided(db, current_user.id, data["farm_id"])

    target_tz = data.get("timezone", reminder.timezone)
    if "scheduled_at" in data and data["scheduled_at"] is not None:
        data["scheduled_at"] = to_utc_datetime(data["scheduled_at"], target_tz)
        reminder.status = "scheduled"

    for field, value in data.items():
        setattr(reminder, field, value)

    db.commit()
    db.refresh(reminder)
    return reminder


def complete_reminder(
    db: Session,
    current_user: User,
    reminder_id: uuid.UUID,
) -> Reminder:
    """Mark an owned reminder as completed."""
    reminder = _get_owned_reminder(db, current_user.id, reminder_id)
    if reminder.status == "cancelled":
        raise BadRequestError(
            message="Cancelled reminders cannot be marked completed.",
            error_code="REMINDER_CANCELLED",
        )
    reminder.status = "completed"
    db.commit()
    db.refresh(reminder)
    return reminder


def cancel_reminder(
    db: Session,
    current_user: User,
    reminder_id: uuid.UUID,
) -> Reminder:
    """Cancel an owned reminder so it will no longer be dispatched."""
    reminder = _get_owned_reminder(db, current_user.id, reminder_id)
    reminder.status = "cancelled"
    db.commit()
    db.refresh(reminder)
    return reminder


def delete_reminder(
    db: Session,
    current_user: User,
    reminder_id: uuid.UUID,
) -> None:
    """Delete an owned reminder."""
    reminder = _get_owned_reminder(db, current_user.id, reminder_id)
    db.delete(reminder)
    db.commit()

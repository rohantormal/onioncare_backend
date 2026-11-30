"""Shared date-range validation, timezone bounds, and scan classification helpers."""

from datetime import date, datetime, time, timedelta, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.farm import Farm
from app.utils.exceptions import BadRequestError, NotFoundError


settings = get_settings()

UNCERTAIN_PREDICTION_STATUSES = frozenset(
    {"low_confidence", "invalid_image", "no_leaf_detected", "failed"}
)
INVALID_OR_FAILED_PREDICTION_STATUSES = frozenset(
    {"invalid_image", "no_leaf_detected", "failed"}
)
VALID_PREDICTION_STATUSES = frozenset({"completed", "mock_prediction"})
WEEK_DEFINITION = "ISO week starting Monday 00:00:00 UTC (PostgreSQL date_trunc('week', created_at AT TIME ZONE 'UTC'))"


def validate_and_resolve_date_bounds(
    start_date: date | None,
    end_date: date | None,
) -> tuple[datetime | None, datetime | None]:
    """
    Validate optional `start_date`/`end_date` filters and convert to UTC bounds.

    `start_dt` is inclusive (`00:00:00 UTC`), while `end_dt` is exclusive
    (`end_date + 1 day` at `00:00:00 UTC`) so boundary dates are always included.
    """
    if start_date and end_date and start_date > end_date:
        raise BadRequestError(
            message="start_date cannot be after end_date",
            error_code="INVALID_DATE_RANGE",
        )

    start_dt = (
        datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        if start_date
        else None
    )
    end_dt = (
        datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        if end_date
        else None
    )
    return start_dt, end_dt


def verify_owned_farm_if_provided(
    db: Session,
    user_id: uuid.UUID,
    farm_id: uuid.UUID | None,
) -> Farm | None:
    """Ensure optional `farm_id` belongs to `user_id` or raise 404 RESOURCE_NOT_FOUND."""
    if farm_id is None:
        return None
    farm = db.scalar(select(Farm).where(Farm.id == farm_id, Farm.user_id == user_id))
    if farm is None:
        raise NotFoundError(
            message="Farm not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return farm


def classify_scan_outcome(
    scan_status: str,
    prediction_status: str | None,
    confidence_score: float | None,
    disease_slug: str | None,
) -> str:
    """
    Classify a scan into a single mutually exclusive analytics bucket:
    'healthy', 'diseased', 'uncertain', or 'failed_or_pending'.
    """
    if scan_status != "completed":
        return "failed_or_pending"

    if prediction_status in INVALID_OR_FAILED_PREDICTION_STATUSES:
        return "failed_or_pending"

    if (
        prediction_status is None
        or prediction_status not in VALID_PREDICTION_STATUSES
        or confidence_score is None
        or confidence_score < settings.AI_CONFIDENCE_THRESHOLD
        or disease_slug is None
    ):
        return "uncertain"

    if disease_slug.lower() == "healthy":
        return "healthy"
    return "diseased"


def safe_percentage(part: int, total: int) -> float:
    """Calculate rounded percentage safely without dividing by zero."""
    if total <= 0:
        return 0.0
    return round((part / total) * 100.0, 2)

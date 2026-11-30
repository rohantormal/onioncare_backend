"""Timezone validation, UTC conversion, and quiet-hours utilities."""

from datetime import datetime, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


QUIET_HOURS_REGEX = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def validate_timezone_name(tz_name: str) -> str:
    """Validate an IANA timezone string (e.g., 'Asia/Kolkata') using zoneinfo."""
    cleaned = tz_name.strip()
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"Invalid IANA timezone: {tz_name!r}") from exc
    return cleaned


def validate_quiet_hour_str(value: str | None) -> str | None:
    """Validate 24-hour 'HH:MM' format for quiet hours."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not QUIET_HOURS_REGEX.match(cleaned):
        raise ValueError("Quiet hour must be in 24-hour HH:MM format (00:00 - 23:59).")
    return cleaned


def to_utc_datetime(dt: datetime, tz_name: str) -> datetime:
    """
    Convert a naive or timezone-aware datetime to UTC using the given IANA timezone.

    If `dt` is naive, it is interpreted in `tz_name` before converting to UTC.
    """
    valid_tz = validate_timezone_name(tz_name)
    if dt.tzinfo is None:
        localized = dt.replace(tzinfo=ZoneInfo(valid_tz))
    else:
        localized = dt
    return localized.astimezone(timezone.utc)


def is_within_quiet_hours(
    now_utc: datetime,
    tz_name: str,
    quiet_start: str | None,
    quiet_end: str | None,
) -> bool:
    """
    Check whether `now_utc` falls inside the user's configured quiet hours.

    Handles both same-day windows (e.g., 13:00-15:00) and overnight windows
    (e.g., 22:00-06:00).
    """
    if not quiet_start or not quiet_end:
        return False

    valid_tz = validate_timezone_name(tz_name)
    local_now = now_utc.astimezone(ZoneInfo(valid_tz)).time()

    start_h, start_m = map(int, quiet_start.split(":"))
    end_h, end_m = map(int, quiet_end.split(":"))
    start_time = time(start_h, start_m)
    end_time = time(end_h, end_m)

    if start_time == end_time:
        return False
    if start_time < end_time:
        return start_time <= local_now < end_time
    # Overnight window (e.g. 22:00 to 06:00)
    return local_now >= start_time or local_now < end_time


def compute_next_occurrence(current_utc: datetime, repeat_rule: str) -> datetime:
    """Compute the next UTC occurrence for a repeating reminder."""
    if repeat_rule == "daily":
        return current_utc + timedelta(days=1)
    if repeat_rule == "weekly":
        return current_utc + timedelta(weeks=1)
    if repeat_rule == "monthly":
        # Safe calendar month increment preserving day where possible
        year = current_utc.year + (1 if current_utc.month == 12 else 0)
        month = 1 if current_utc.month == 12 else current_utc.month + 1
        max_day = [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
        return current_utc.replace(year=year, month=month, day=min(current_utc.day, max_day))
    return current_utc

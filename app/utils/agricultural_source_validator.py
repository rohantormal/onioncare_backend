"""Agricultural verification and safety validation utilities."""

from datetime import datetime, timezone

from app.utils.exceptions import BadRequestError


def validate_verified_source(
    is_verified: bool,
    source_reference: str | None,
    entity_label: str = "recommendation",
) -> datetime | None:
    """
    Enforce that no record can be marked verified without a valid agricultural source reference.

    Returns the UTC verification timestamp when `is_verified` is True, or None otherwise.
    """
    cleaned_source = source_reference.strip() if source_reference else ""
    if is_verified:
        if len(cleaned_source) < 5:
            raise BadRequestError(
                message=(
                    f"Cannot mark {entity_label} as verified without a valid "
                    "agricultural source_reference."
                ),
                error_code="SOURCE_REFERENCE_REQUIRED",
            )
        return datetime.now(timezone.utc)
    return None


def resolve_recommendation_status(has_verified: bool, has_any: bool) -> str:
    """Return explicit verification status string without misrepresenting unverified guidance."""
    if has_verified:
        return "verified"
    if has_any:
        return "not_verified"
    return "not_verified"

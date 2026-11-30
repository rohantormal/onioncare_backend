"""Shared helper functions for admin CRUD, verification, and active status updates."""

from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.utils.agricultural_source_validator import validate_verified_source
from app.utils.exceptions import NotFoundError


def get_or_404(
    db: Session,
    model: type[Any],
    record_id: uuid.UUID,
    label: str,
) -> Any:
    """Fetch a model instance by UUID primary key or raise 404 RESOURCE_NOT_FOUND."""
    record = db.get(model, record_id)
    if record is None:
        raise NotFoundError(
            message=f"{label} not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return record


def apply_verification_fields(
    record: Any,
    is_verified: bool,
    source_reference: str | None,
    entity_label: str,
) -> None:
    """Validate source reference and update verification fields consistently."""
    verified_at = validate_verified_source(
        is_verified=is_verified,
        source_reference=source_reference,
        entity_label=entity_label,
    )
    record.is_verified = is_verified
    if source_reference is not None:
        record.source_reference = source_reference.strip() or None
    record.last_verified_at = verified_at

"""Business logic for filtering and listing localized Healthy Crop Tips."""

from typing import Literal
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.crop_tip import CropTip
from app.schemas.common_schema import PaginatedData
from app.schemas.crop_tip_schema import CropTipCreate, CropTipResponse, CropTipUpdate
from app.services.admin_helpers import apply_verification_fields, get_or_404
from app.utils.agricultural_source_validator import validate_verified_source
from app.utils.exceptions import NotFoundError
from app.utils.pagination import paginate_select


def list_crop_tips(
    db: Session,
    language: Literal["English", "Marathi", "Hindi"] | None = None,
    category: str | None = None,
    crop_stage: str | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[CropTipResponse]:
    """Return active crop tips filtered by language, category, and crop stage."""
    stmt = select(CropTip).where(CropTip.is_active.is_(True))

    if language:
        stmt = stmt.where(CropTip.language == language)
    if category and category.strip():
        stmt = stmt.where(CropTip.category.ilike(category.strip()))
    if crop_stage and crop_stage.strip():
        stmt = stmt.where(CropTip.crop_stage.ilike(f"%{crop_stage.strip()}%"))

    stmt = stmt.order_by(CropTip.created_at.desc(), CropTip.title.asc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[CropTipResponse](
        items=[CropTipResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def list_crop_tip_categories(
    db: Session,
    language: Literal["English", "Marathi", "Hindi"] | None = None,
) -> list[str]:
    """Return distinct categories for active crop tips."""
    stmt = (
        select(CropTip.category)
        .where(CropTip.is_active.is_(True))
        .distinct()
        .order_by(CropTip.category.asc())
    )
    if language:
        stmt = stmt.where(CropTip.language == language)
    return list(db.scalars(stmt).all())


def get_crop_tip_by_id(db: Session, tip_id: uuid.UUID) -> CropTip:
    """Return an active crop tip by UUID or raise 404 RESOURCE_NOT_FOUND."""
    tip = db.scalar(
        select(CropTip).where(
            CropTip.id == tip_id,
            CropTip.is_active.is_(True),
        )
    )
    if tip is None:
        raise NotFoundError(
            message="Crop tip not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return tip


def create_crop_tip(db: Session, payload: CropTipCreate) -> CropTip:
    """Admin-only creation of a localized crop tip."""
    verified_at = validate_verified_source(
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
        entity_label="crop tip",
    )
    record = CropTip(
        title=payload.title,
        description=payload.description,
        category=payload.category,
        language=payload.language,
        crop_stage=payload.crop_stage,
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
        is_verified=payload.is_verified,
        is_active=payload.is_active,
        last_verified_at=verified_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_crop_tip(
    db: Session,
    tip_id: uuid.UUID,
    payload: CropTipUpdate,
) -> CropTip:
    """Admin-only update of a crop tip."""
    record = get_or_404(db, CropTip, tip_id, "Crop tip")
    data = payload.model_dump(exclude_unset=True)
    next_verified = data.pop("is_verified", record.is_verified)
    next_source = data.pop("source_reference", record.source_reference)

    for field, value in data.items():
        setattr(record, field, value)

    if "is_verified" in payload.model_fields_set or "source_reference" in payload.model_fields_set:
        apply_verification_fields(
            record=record,
            is_verified=next_verified,
            source_reference=next_source,
            entity_label="crop tip",
        )

    db.commit()
    db.refresh(record)
    return record


def set_crop_tip_verification(
    db: Session,
    tip_id: uuid.UUID,
    is_verified: bool,
    source_reference: str | None = None,
) -> CropTip:
    """Admin-only verification toggle for a crop tip."""
    record = get_or_404(db, CropTip, tip_id, "Crop tip")
    effective_source = source_reference if source_reference is not None else record.source_reference
    apply_verification_fields(
        record=record,
        is_verified=is_verified,
        source_reference=effective_source,
        entity_label="crop tip",
    )
    db.commit()
    db.refresh(record)
    return record


def set_crop_tip_active(
    db: Session,
    tip_id: uuid.UUID,
    is_active: bool,
) -> CropTip:
    """Admin-only active status toggle for a crop tip."""
    record = get_or_404(db, CropTip, tip_id, "Crop tip")
    record.is_active = is_active
    db.commit()
    db.refresh(record)
    return record


def delete_crop_tip(db: Session, tip_id: uuid.UUID) -> None:
    """Admin-only deletion of a crop tip."""
    record = get_or_404(db, CropTip, tip_id, "Crop tip")
    db.delete(record)
    db.commit()

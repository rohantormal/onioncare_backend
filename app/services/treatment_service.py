"""Business logic for Onion Disease Treatment guidance and admin management."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.disease import Disease
from app.models.disease_treatment import DiseaseTreatment
from app.schemas.common_schema import PaginatedData
from app.schemas.treatment_schema import (
    DiseaseTreatmentCreate,
    DiseaseTreatmentResponse,
    DiseaseTreatmentUpdate,
)
from app.services.admin_helpers import apply_verification_fields, get_or_404
from app.utils.agricultural_source_validator import validate_verified_source
from app.utils.exceptions import BadRequestError, NotFoundError
from app.utils.pagination import paginate_select


def serialize_treatment(
    item: DiseaseTreatment,
    mask_unverified_chemical: bool = True,
) -> DiseaseTreatmentResponse:
    """Serialize a DiseaseTreatment, hiding chemical guidance unless verified."""
    return DiseaseTreatmentResponse(
        id=item.id,
        disease_id=item.disease_id,
        disease_name=item.disease.name if item.disease else None,
        treatment_overview=item.treatment_overview,
        cultural_management=item.cultural_management,
        sanitation_practices=item.sanitation_practices,
        preventive_measures=item.preventive_measures,
        organic_management_options=item.organic_management_options,
        chemical_treatment_info=(
            item.chemical_treatment_info
            if (not mask_unverified_chemical or item.is_verified)
            else None
        ),
        source_reference=item.source_reference,
        is_verified=item.is_verified,
        is_active=item.is_active,
        last_verified_at=item.last_verified_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def list_disease_treatments(
    db: Session,
    verified_only: bool = False,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[DiseaseTreatmentResponse]:
    """List active disease treatments with optional verified-only filtering."""
    stmt = (
        select(DiseaseTreatment)
        .options(joinedload(DiseaseTreatment.disease))
        .where(DiseaseTreatment.is_active.is_(True))
    )
    if verified_only:
        stmt = stmt.where(DiseaseTreatment.is_verified.is_(True))

    stmt = stmt.order_by(
        DiseaseTreatment.is_verified.desc(),
        DiseaseTreatment.updated_at.desc(),
    )
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[DiseaseTreatmentResponse](
        items=[serialize_treatment(item) for item in items],
        pagination=pagination,
    )


def get_treatments_by_disease(
    db: Session,
    disease_id: uuid.UUID,
) -> tuple[Disease, list[DiseaseTreatmentResponse], str]:
    """
    Fetch active treatment records for a specific disease.

    Healthy classifications receive preventive guidance messaging rather than
    disease treatment entries.
    """
    disease = db.scalar(
        select(Disease).where(Disease.id == disease_id, Disease.is_active.is_(True))
    )
    if disease is None:
        raise NotFoundError(
            message="Disease record not found",
            error_code="RESOURCE_NOT_FOUND",
        )

    if disease.slug.lower() == "healthy":
        return (
            disease,
            [],
            "Healthy onion crops require preventive crop-care practices rather than disease treatment.",
        )

    rows = list(
        db.scalars(
            select(DiseaseTreatment)
            .options(joinedload(DiseaseTreatment.disease))
            .where(
                DiseaseTreatment.disease_id == disease.id,
                DiseaseTreatment.is_active.is_(True),
            )
            .order_by(DiseaseTreatment.is_verified.desc(), DiseaseTreatment.created_at.desc())
        ).all()
    )
    return (
        disease,
        [serialize_treatment(item) for item in rows],
        "Disease treatment records retrieved successfully",
    )


def create_disease_treatment(
    db: Session,
    payload: DiseaseTreatmentCreate,
) -> DiseaseTreatment:
    """Admin-only creation of a disease treatment record."""
    disease = get_or_404(db, Disease, payload.disease_id, "Disease")
    if disease.slug.lower() == "healthy":
        raise BadRequestError(
            message="Healthy classification cannot receive disease chemical treatments; use Crop Tips instead.",
            error_code="INVALID_DISEASE_TARGET",
        )

    verified_at = validate_verified_source(
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
        entity_label="disease treatment",
    )
    record = DiseaseTreatment(
        disease_id=payload.disease_id,
        treatment_overview=payload.treatment_overview,
        cultural_management=payload.cultural_management,
        sanitation_practices=payload.sanitation_practices,
        preventive_measures=payload.preventive_measures,
        organic_management_options=payload.organic_management_options,
        chemical_treatment_info=payload.chemical_treatment_info,
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
        is_verified=payload.is_verified,
        is_active=payload.is_active,
        last_verified_at=verified_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_disease_treatment(
    db: Session,
    treatment_id: uuid.UUID,
    payload: DiseaseTreatmentUpdate,
) -> DiseaseTreatment:
    """Admin-only update of a disease treatment record."""
    record = get_or_404(db, DiseaseTreatment, treatment_id, "Disease treatment")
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
            entity_label="disease treatment",
        )

    db.commit()
    db.refresh(record)
    return record


def set_treatment_verification(
    db: Session,
    treatment_id: uuid.UUID,
    is_verified: bool,
    source_reference: str | None = None,
) -> DiseaseTreatment:
    """Admin-only verification toggle requiring an agricultural source reference."""
    record = get_or_404(db, DiseaseTreatment, treatment_id, "Disease treatment")
    effective_source = source_reference if source_reference is not None else record.source_reference
    apply_verification_fields(
        record=record,
        is_verified=is_verified,
        source_reference=effective_source,
        entity_label="disease treatment",
    )
    db.commit()
    db.refresh(record)
    return record


def set_treatment_active(
    db: Session,
    treatment_id: uuid.UUID,
    is_active: bool,
) -> DiseaseTreatment:
    """Admin-only active status toggle for a disease treatment."""
    record = get_or_404(db, DiseaseTreatment, treatment_id, "Disease treatment")
    record.is_active = is_active
    db.commit()
    db.refresh(record)
    return record


def delete_disease_treatment(db: Session, treatment_id: uuid.UUID) -> None:
    """Admin-only deletion of a disease treatment record."""
    record = get_or_404(db, DiseaseTreatment, treatment_id, "Disease treatment")
    db.delete(record)
    db.commit()

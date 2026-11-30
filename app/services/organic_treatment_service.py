"""Business logic for Organic and Cultural Onion Treatments."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.disease import Disease
from app.models.organic_treatment import OrganicTreatment
from app.schemas.common_schema import PaginatedData
from app.schemas.organic_treatment_schema import (
    OrganicTreatmentCreate,
    OrganicTreatmentResponse,
    OrganicTreatmentUpdate,
)
from app.services.admin_helpers import apply_verification_fields, get_or_404
from app.utils.agricultural_source_validator import validate_verified_source
from app.utils.exceptions import NotFoundError
from app.utils.pagination import paginate_select


def serialize_organic(item: OrganicTreatment) -> OrganicTreatmentResponse:
    """Serialize an OrganicTreatment ORM instance."""
    return OrganicTreatmentResponse(
        id=item.id,
        disease_id=item.disease_id,
        disease_name=item.disease.name if item.disease else None,
        title=item.title,
        category=item.category,
        description=item.description,
        application_steps=item.application_steps,
        precautions=item.precautions,
        is_biological_product=item.is_biological_product,
        source_reference=item.source_reference,
        is_verified=item.is_verified,
        is_active=item.is_active,
        last_verified_at=item.last_verified_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def list_organic_treatments(
    db: Session,
    category: str | None = None,
    verified_only: bool = False,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[OrganicTreatmentResponse]:
    """List active organic and cultural management treatments."""
    stmt = (
        select(OrganicTreatment)
        .options(joinedload(OrganicTreatment.disease))
        .where(OrganicTreatment.is_active.is_(True))
    )
    if category and category.strip():
        stmt = stmt.where(OrganicTreatment.category.ilike(category.strip()))
    if verified_only:
        stmt = stmt.where(OrganicTreatment.is_verified.is_(True))

    stmt = stmt.order_by(OrganicTreatment.is_verified.desc(), OrganicTreatment.title.asc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[OrganicTreatmentResponse](
        items=[serialize_organic(item) for item in items],
        pagination=pagination,
    )


def get_organic_treatments_by_disease(
    db: Session,
    disease_id: uuid.UUID,
) -> list[OrganicTreatmentResponse]:
    """Fetch active organic and cultural practices linked to a specific disease."""
    disease = db.scalar(
        select(Disease).where(Disease.id == disease_id, Disease.is_active.is_(True))
    )
    if disease is None:
        raise NotFoundError(
            message="Disease record not found",
            error_code="RESOURCE_NOT_FOUND",
        )

    rows = list(
        db.scalars(
            select(OrganicTreatment)
            .options(joinedload(OrganicTreatment.disease))
            .where(
                OrganicTreatment.disease_id == disease.id,
                OrganicTreatment.is_active.is_(True),
            )
            .order_by(OrganicTreatment.is_verified.desc(), OrganicTreatment.title.asc())
        ).all()
    )
    return [serialize_organic(item) for item in rows]


def create_organic_treatment(
    db: Session,
    payload: OrganicTreatmentCreate,
) -> OrganicTreatment:
    """Admin-only creation of an organic or cultural treatment record."""
    if payload.disease_id is not None:
        get_or_404(db, Disease, payload.disease_id, "Disease")

    verified_at = validate_verified_source(
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
        entity_label="organic treatment",
    )
    record = OrganicTreatment(
        disease_id=payload.disease_id,
        title=payload.title,
        category=payload.category,
        description=payload.description,
        application_steps=payload.application_steps,
        precautions=payload.precautions,
        is_biological_product=payload.is_biological_product,
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
        is_verified=payload.is_verified,
        is_active=payload.is_active,
        last_verified_at=verified_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_organic_treatment(
    db: Session,
    treatment_id: uuid.UUID,
    payload: OrganicTreatmentUpdate,
) -> OrganicTreatment:
    """Admin-only update of an organic or cultural treatment record."""
    record = get_or_404(db, OrganicTreatment, treatment_id, "Organic treatment")
    data = payload.model_dump(exclude_unset=True)

    if data.get("disease_id") is not None:
        get_or_404(db, Disease, data["disease_id"], "Disease")

    next_verified = data.pop("is_verified", record.is_verified)
    next_source = data.pop("source_reference", record.source_reference)

    for field, value in data.items():
        setattr(record, field, value)

    if "is_verified" in payload.model_fields_set or "source_reference" in payload.model_fields_set:
        apply_verification_fields(
            record=record,
            is_verified=next_verified,
            source_reference=next_source,
            entity_label="organic treatment",
        )

    db.commit()
    db.refresh(record)
    return record


def set_organic_verification(
    db: Session,
    treatment_id: uuid.UUID,
    is_verified: bool,
    source_reference: str | None = None,
) -> OrganicTreatment:
    """Admin-only verification toggle for an organic treatment."""
    record = get_or_404(db, OrganicTreatment, treatment_id, "Organic treatment")
    effective_source = source_reference if source_reference is not None else record.source_reference
    apply_verification_fields(
        record=record,
        is_verified=is_verified,
        source_reference=effective_source,
        entity_label="organic treatment",
    )
    db.commit()
    db.refresh(record)
    return record


def set_organic_active(
    db: Session,
    treatment_id: uuid.UUID,
    is_active: bool,
) -> OrganicTreatment:
    """Admin-only active status toggle for an organic treatment."""
    record = get_or_404(db, OrganicTreatment, treatment_id, "Organic treatment")
    record.is_active = is_active
    db.commit()
    db.refresh(record)
    return record


def delete_organic_treatment(db: Session, treatment_id: uuid.UUID) -> None:
    """Admin-only deletion of an organic treatment record."""
    record = get_or_404(db, OrganicTreatment, treatment_id, "Organic treatment")
    db.delete(record)
    db.commit()

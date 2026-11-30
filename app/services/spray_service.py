"""Business logic for verified Spray Recommendations and admin management."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.disease import Disease
from app.models.spray_recommendation import SprayRecommendation
from app.schemas.common_schema import PaginatedData
from app.schemas.spray_schema import (
    SprayRecommendationCreate,
    SprayRecommendationDiseaseBundle,
    SprayRecommendationResponse,
    SprayRecommendationUpdate,
)
from app.services.admin_helpers import apply_verification_fields, get_or_404
from app.utils.agricultural_source_validator import validate_verified_source
from app.utils.exceptions import BadRequestError, NotFoundError
from app.utils.pagination import paginate_select


def serialize_spray(item: SprayRecommendation) -> SprayRecommendationResponse:
    """Serialize a SprayRecommendation ORM record."""
    return SprayRecommendationResponse(
        id=item.id,
        disease_id=item.disease_id,
        disease_name=item.disease.name if item.disease else None,
        product_name=item.product_name,
        active_ingredient=item.active_ingredient,
        product_category=item.product_category,
        purpose=item.purpose,
        dosage=item.dosage,
        dosage_unit=item.dosage_unit,
        application_method=item.application_method,
        application_timing=item.application_timing,
        repeat_interval=item.repeat_interval,
        precautions=item.precautions,
        pre_harvest_interval=item.pre_harvest_interval,
        crop_restriction=item.crop_restriction,
        region_restriction=item.region_restriction,
        source_reference=item.source_reference,
        is_verified=item.is_verified,
        is_active=item.is_active,
        last_verified_at=item.last_verified_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def list_verified_sprays(
    db: Session,
    disease_id: uuid.UUID | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[SprayRecommendationResponse]:
    """
    List strictly verified and active spray recommendations.

    Unverified chemical entries are excluded from public spray listings.
    """
    stmt = (
        select(SprayRecommendation)
        .options(joinedload(SprayRecommendation.disease))
        .where(
            SprayRecommendation.is_active.is_(True),
            SprayRecommendation.is_verified.is_(True),
            SprayRecommendation.source_reference.is_not(None),
        )
    )
    if disease_id is not None:
        stmt = stmt.where(SprayRecommendation.disease_id == disease_id)

    stmt = stmt.order_by(SprayRecommendation.product_name.asc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[SprayRecommendationResponse](
        items=[serialize_spray(item) for item in items],
        pagination=pagination,
    )


def get_sprays_for_disease(
    db: Session,
    disease_id: uuid.UUID,
) -> SprayRecommendationDiseaseBundle:
    """
    Return verified spray recommendations for a disease.

    If no verified chemical guidance exists, returns `recommendation_status='not_verified'`
    with an empty list instead of exposing unverified chemical dosages.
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
        return SprayRecommendationDiseaseBundle(
            disease_id=disease.id,
            disease_name=disease.name,
            recommendation_status="not_verified",
            notice="Healthy onion crops do not require chemical spray recommendations.",
            items=[],
        )

    verified_rows = list(
        db.scalars(
            select(SprayRecommendation)
            .options(joinedload(SprayRecommendation.disease))
            .where(
                SprayRecommendation.disease_id == disease.id,
                SprayRecommendation.is_active.is_(True),
                SprayRecommendation.is_verified.is_(True),
                SprayRecommendation.source_reference.is_not(None),
            )
            .order_by(SprayRecommendation.product_name.asc())
        ).all()
    )

    if not verified_rows:
        return SprayRecommendationDiseaseBundle(
            disease_id=disease.id,
            disease_name=disease.name,
            recommendation_status="not_verified",
            notice=(
                "No verified spray recommendation is available for this disease. "
                "Consult an authorized local agronomist or CIBRC-approved label."
            ),
            items=[],
        )

    return SprayRecommendationDiseaseBundle(
        disease_id=disease.id,
        disease_name=disease.name,
        recommendation_status="verified",
        notice="Verified agricultural spray recommendations retrieved. Always follow product label and PPE rules.",
        items=[serialize_spray(item) for item in verified_rows],
    )


def create_spray(
    db: Session,
    payload: SprayRecommendationCreate,
) -> SprayRecommendation:
    """Admin-only creation of a spray recommendation."""
    disease = get_or_404(db, Disease, payload.disease_id, "Disease")
    if disease.slug.lower() == "healthy":
        raise BadRequestError(
            message="Healthy classification cannot have chemical spray recommendations.",
            error_code="INVALID_DISEASE_TARGET",
        )

    verified_at = validate_verified_source(
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
        entity_label="spray recommendation",
    )
    record = SprayRecommendation(
        disease_id=payload.disease_id,
        product_name=payload.product_name,
        active_ingredient=payload.active_ingredient,
        product_category=payload.product_category,
        purpose=payload.purpose,
        dosage=payload.dosage,
        dosage_unit=payload.dosage_unit,
        application_method=payload.application_method,
        application_timing=payload.application_timing,
        repeat_interval=payload.repeat_interval,
        precautions=payload.precautions,
        pre_harvest_interval=payload.pre_harvest_interval,
        crop_restriction=payload.crop_restriction,
        region_restriction=payload.region_restriction,
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
        is_verified=payload.is_verified,
        is_active=payload.is_active,
        last_verified_at=verified_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_spray(
    db: Session,
    spray_id: uuid.UUID,
    payload: SprayRecommendationUpdate,
) -> SprayRecommendation:
    """Admin-only update of a spray recommendation."""
    record = get_or_404(db, SprayRecommendation, spray_id, "Spray recommendation")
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
            entity_label="spray recommendation",
        )

    db.commit()
    db.refresh(record)
    return record


def set_spray_verification(
    db: Session,
    spray_id: uuid.UUID,
    is_verified: bool,
    source_reference: str | None = None,
) -> SprayRecommendation:
    """Admin-only verification toggle for a spray recommendation."""
    record = get_or_404(db, SprayRecommendation, spray_id, "Spray recommendation")
    effective_source = source_reference if source_reference is not None else record.source_reference
    apply_verification_fields(
        record=record,
        is_verified=is_verified,
        source_reference=effective_source,
        entity_label="spray recommendation",
    )
    db.commit()
    db.refresh(record)
    return record


def set_spray_active(
    db: Session,
    spray_id: uuid.UUID,
    is_active: bool,
) -> SprayRecommendation:
    """Admin-only active status toggle for a spray recommendation."""
    record = get_or_404(db, SprayRecommendation, spray_id, "Spray recommendation")
    record.is_active = is_active
    db.commit()
    db.refresh(record)
    return record


def delete_spray(db: Session, spray_id: uuid.UUID) -> None:
    """Admin-only deletion of a spray recommendation."""
    record = get_or_404(db, SprayRecommendation, spray_id, "Spray recommendation")
    db.delete(record)
    db.commit()

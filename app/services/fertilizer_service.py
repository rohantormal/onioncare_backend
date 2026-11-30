"""Business logic for querying and searching the Fertilizer Guide."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.farm import Farm
from app.models.fertilizer import Fertilizer
from app.models.fertilizer_recommendation import FertilizerRecommendation
from app.models.user import User
from app.schemas.common_schema import PaginatedData
from app.schemas.fertilizer_schema import (
    FertilizerCreate,
    FertilizerRecommendationBundle,
    FertilizerRecommendationCreate,
    FertilizerRecommendationResponse,
    FertilizerRecommendationUpdate,
    FertilizerResponse,
    FertilizerUpdate,
)
from app.services.admin_helpers import apply_verification_fields, get_or_404
from app.utils.agricultural_source_validator import validate_verified_source
from app.utils.exceptions import NotFoundError
from app.utils.pagination import paginate_select


def list_fertilizers(
    db: Session,
    crop_stage: str | None = None,
    verified_only: bool = False,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[FertilizerResponse]:
    """List active fertilizer entries with optional crop stage and verification filtering."""
    stmt = select(Fertilizer).where(Fertilizer.is_active.is_(True))

    if crop_stage and crop_stage.strip():
        stmt = stmt.where(Fertilizer.crop_stage.ilike(f"%{crop_stage.strip()}%"))
    if verified_only:
        stmt = stmt.where(Fertilizer.is_verified.is_(True))

    stmt = stmt.order_by(Fertilizer.is_verified.desc(), Fertilizer.name.asc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[FertilizerResponse](
        items=[FertilizerResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def search_fertilizers(
    db: Session,
    query: str,
    crop_stage: str | None = None,
    verified_only: bool = False,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[FertilizerResponse]:
    """Search active fertilizers by name, type, or nutrient composition."""
    pattern = f"%{query.strip()}%"
    stmt = select(Fertilizer).where(
        Fertilizer.is_active.is_(True),
        or_(
            Fertilizer.name.ilike(pattern),
            Fertilizer.fertilizer_type.ilike(pattern),
            Fertilizer.nutrient_composition.ilike(pattern),
        ),
    )
    if crop_stage and crop_stage.strip():
        stmt = stmt.where(Fertilizer.crop_stage.ilike(f"%{crop_stage.strip()}%"))
    if verified_only:
        stmt = stmt.where(Fertilizer.is_verified.is_(True))

    stmt = stmt.order_by(Fertilizer.is_verified.desc(), Fertilizer.name.asc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[FertilizerResponse](
        items=[FertilizerResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def get_fertilizer_by_id(db: Session, fertilizer_id: uuid.UUID) -> Fertilizer:
    """Return an active fertilizer record by UUID or raise 404 RESOURCE_NOT_FOUND."""
    fertilizer = db.scalar(
        select(Fertilizer).where(
            Fertilizer.id == fertilizer_id,
            Fertilizer.is_active.is_(True),
        )
    )
    if fertilizer is None:
        raise NotFoundError(
            message="Fertilizer record not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return fertilizer


def serialize_fertilizer_recommendation(
    item: FertilizerRecommendation,
) -> FertilizerRecommendationResponse:
    """Serialize a FertilizerRecommendation ORM record."""
    return FertilizerRecommendationResponse(
        id=item.id,
        fertilizer_id=item.fertilizer_id,
        fertilizer_name=item.fertilizer.name if item.fertilizer else None,
        crop_stage=item.crop_stage,
        soil_type=item.soil_type,
        region=item.region,
        irrigation_method=item.irrigation_method,
        soil_test_required=item.soil_test_required,
        guidance_notes=item.guidance_notes,
        dosage_guidance=item.dosage_guidance if item.is_verified else None,
        source_reference=item.source_reference,
        is_verified=item.is_verified,
        is_active=item.is_active,
        last_verified_at=item.last_verified_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def get_context_fertilizer_recommendations(
    db: Session,
    current_user: User,
    crop_stage: str | None = None,
    farm_id: uuid.UUID | None = None,
    soil_type: str | None = None,
    region: str | None = None,
    soil_test_available: bool = False,
) -> FertilizerRecommendationBundle:
    """
    Fetch verified fertilizer recommendations based on crop stage, farm, soil,
    and region context. Explains missing context instead of inventing dosages.
    """
    resolved_soil = soil_type.strip() if soil_type and soil_type.strip() else None
    resolved_region = region.strip() if region and region.strip() else None

    if farm_id is not None:
        farm = db.scalar(
            select(Farm).where(Farm.id == farm_id, Farm.user_id == current_user.id)
        )
        if farm is None:
            raise NotFoundError(
                message="Farm not found",
                error_code="RESOURCE_NOT_FOUND",
            )
        if not resolved_soil and farm.soil_type:
            resolved_soil = farm.soil_type
        if not resolved_region:
            resolved_region = farm.district or farm.state or farm.location

    resolved_stage = crop_stage.strip() if crop_stage and crop_stage.strip() else None

    missing_context: list[str] = []
    if not resolved_stage:
        missing_context.append("crop_stage (e.g., Basal, Transplanting, Vegetative, Bulb Development)")
    if not resolved_soil:
        missing_context.append("soil_type (or farm_id with soil_type configured)")
    if not soil_test_available:
        missing_context.append("soil_test_available (soil test NPK results recommended before fixed dosing)")

    stmt = (
        select(FertilizerRecommendation)
        .options(joinedload(FertilizerRecommendation.fertilizer))
        .where(
            FertilizerRecommendation.is_active.is_(True),
            FertilizerRecommendation.is_verified.is_(True),
            FertilizerRecommendation.source_reference.is_not(None),
        )
    )
    if resolved_stage:
        stmt = stmt.where(FertilizerRecommendation.crop_stage.ilike(f"%{resolved_stage}%"))
    if resolved_soil:
        stmt = stmt.where(
            (FertilizerRecommendation.soil_type.is_(None))
            | (FertilizerRecommendation.soil_type.ilike(f"%{resolved_soil}%"))
        )
    if resolved_region:
        stmt = stmt.where(
            (FertilizerRecommendation.region.is_(None))
            | (FertilizerRecommendation.region.ilike(f"%{resolved_region}%"))
        )

    rows = list(db.scalars(stmt.order_by(FertilizerRecommendation.crop_stage.asc())).all())
    items = [serialize_fertilizer_recommendation(item) for item in rows]

    if not resolved_stage or not resolved_soil:
        status_label = "insufficient_context"
        notice = (
            "Insufficient crop stage or soil context for tailored dosage guidance. "
            "Provide crop_stage and soil_type (or farm_id) and verify soil test results."
        )
    elif not items:
        status_label = "not_verified"
        notice = (
            "No verified fertilizer recommendation matches the provided crop stage and soil context. "
            "Do not apply unverified dosages; consult local soil testing advisory."
        )
    else:
        status_label = "verified"
        notice = (
            "Verified agricultural fertilizer guidance matched. Adjust exact field dosage "
            "according to soil test report and local extension guidelines."
        )

    return FertilizerRecommendationBundle(
        recommendation_status=status_label,
        provided_context={
            "crop_stage": resolved_stage,
            "soil_type": resolved_soil,
            "region": resolved_region,
            "soil_test_available": soil_test_available,
        },
        missing_context=missing_context,
        notice=notice,
        items=items,
    )


def create_fertilizer(db: Session, payload: FertilizerCreate) -> Fertilizer:
    """Admin-only creation of a fertilizer record."""
    verified_at = validate_verified_source(
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
        entity_label="fertilizer",
    )
    record = Fertilizer(
        name=payload.name,
        fertilizer_type=payload.fertilizer_type,
        nutrient_composition=payload.nutrient_composition,
        nitrogen_info=payload.nitrogen_info,
        phosphorus_info=payload.phosphorus_info,
        potassium_info=payload.potassium_info,
        crop_stage=payload.crop_stage,
        dosage=payload.dosage,
        dosage_unit=payload.dosage_unit,
        application_method=payload.application_method,
        soil_considerations=payload.soil_considerations,
        irrigation_considerations=payload.irrigation_considerations,
        precautions=payload.precautions,
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
        is_verified=payload.is_verified,
        is_active=payload.is_active,
        last_verified_at=verified_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_fertilizer(
    db: Session,
    fertilizer_id: uuid.UUID,
    payload: FertilizerUpdate,
) -> Fertilizer:
    """Admin-only update of a fertilizer record."""
    record = get_or_404(db, Fertilizer, fertilizer_id, "Fertilizer")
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
            entity_label="fertilizer",
        )

    db.commit()
    db.refresh(record)
    return record


def set_fertilizer_verification(
    db: Session,
    fertilizer_id: uuid.UUID,
    is_verified: bool,
    source_reference: str | None = None,
) -> Fertilizer:
    """Admin-only verification toggle for a fertilizer entry."""
    record = get_or_404(db, Fertilizer, fertilizer_id, "Fertilizer")
    effective_source = source_reference if source_reference is not None else record.source_reference
    apply_verification_fields(
        record=record,
        is_verified=is_verified,
        source_reference=effective_source,
        entity_label="fertilizer",
    )
    db.commit()
    db.refresh(record)
    return record


def set_fertilizer_active(
    db: Session,
    fertilizer_id: uuid.UUID,
    is_active: bool,
) -> Fertilizer:
    """Admin-only active status toggle for a fertilizer entry."""
    record = get_or_404(db, Fertilizer, fertilizer_id, "Fertilizer")
    record.is_active = is_active
    db.commit()
    db.refresh(record)
    return record


def delete_fertilizer(db: Session, fertilizer_id: uuid.UUID) -> None:
    """Admin-only deletion of a fertilizer entry."""
    record = get_or_404(db, Fertilizer, fertilizer_id, "Fertilizer")
    db.delete(record)
    db.commit()


def create_fertilizer_recommendation(
    db: Session,
    payload: FertilizerRecommendationCreate,
) -> FertilizerRecommendation:
    """Admin-only creation of a context-aware fertilizer recommendation."""
    get_or_404(db, Fertilizer, payload.fertilizer_id, "Fertilizer")
    verified_at = validate_verified_source(
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
        entity_label="fertilizer recommendation",
    )
    record = FertilizerRecommendation(
        fertilizer_id=payload.fertilizer_id,
        crop_stage=payload.crop_stage,
        soil_type=payload.soil_type,
        region=payload.region,
        irrigation_method=payload.irrigation_method,
        soil_test_required=payload.soil_test_required,
        guidance_notes=payload.guidance_notes,
        dosage_guidance=payload.dosage_guidance,
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
        is_verified=payload.is_verified,
        is_active=payload.is_active,
        last_verified_at=verified_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_fertilizer_recommendation(
    db: Session,
    recommendation_id: uuid.UUID,
    payload: FertilizerRecommendationUpdate,
) -> FertilizerRecommendation:
    """Admin-only update of a fertilizer recommendation."""
    record = get_or_404(
        db, FertilizerRecommendation, recommendation_id, "Fertilizer recommendation"
    )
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
            entity_label="fertilizer recommendation",
        )

    db.commit()
    db.refresh(record)
    return record


def delete_fertilizer_recommendation(
    db: Session,
    recommendation_id: uuid.UUID,
) -> None:
    """Admin-only deletion of a fertilizer recommendation."""
    record = get_or_404(
        db, FertilizerRecommendation, recommendation_id, "Fertilizer recommendation"
    )
    db.delete(record)
    db.commit()

"""Business logic for paginated Date-wise Scan Reports and Recommendation Reports."""

from datetime import date
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.disease import Disease
from app.models.disease_treatment import DiseaseTreatment
from app.models.farm import Farm
from app.models.organic_treatment import OrganicTreatment
from app.models.recommendation_history import RecommendationHistory
from app.models.scan import Scan
from app.models.spray_recommendation import SprayRecommendation
from app.models.user import User
from app.schemas.common_schema import PaginatedData, build_pagination_meta
from app.schemas.report_schema import RecommendationReportItem, ScanReportItem
from app.services.analytics_service import _top_result_subquery
from app.utils.pagination import paginate_select
from app.utils.report_helpers import (
    validate_and_resolve_date_bounds,
    verify_owned_farm_if_provided,
)


def get_scan_reports(
    db: Session,
    current_user: User,
    start_date: date | None = None,
    end_date: date | None = None,
    farm_id: uuid.UUID | None = None,
    disease_id: uuid.UUID | None = None,
    prediction_status: str | None = None,
    scan_status: str | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[ScanReportItem]:
    """Return paginated, filtered date-wise scan reports strictly for the authenticated user."""
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    verify_owned_farm_if_provided(db, current_user.id, farm_id)

    top_sq = _top_result_subquery()
    conditions = [Scan.user_id == current_user.id]
    if start_dt is not None:
        conditions.append(Scan.created_at >= start_dt)
    if end_dt is not None:
        conditions.append(Scan.created_at < end_dt)
    if farm_id is not None:
        conditions.append(Scan.farm_id == farm_id)
    if disease_id is not None:
        conditions.append(top_sq.c.disease_id == disease_id)
    if prediction_status and prediction_status.strip():
        conditions.append(top_sq.c.prediction_status == prediction_status.strip())
    if scan_status and scan_status.strip():
        conditions.append(Scan.status == scan_status.strip())

    base_stmt = (
        select(
            Scan.id.label("scan_id"),
            Scan.created_at.label("scan_date"),
            Scan.farm_id.label("farm_id"),
            Farm.farm_name.label("farm_name"),
            Disease.name.label("predicted_disease"),
            top_sq.c.confidence_score.label("confidence"),
            top_sq.c.prediction_status.label("prediction_status"),
            Scan.status.label("scan_status"),
        )
        .select_from(Scan)
        .outerjoin(Farm, Farm.id == Scan.farm_id)
        .outerjoin(top_sq, top_sq.c.scan_id == Scan.id)
        .outerjoin(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions)
    )

    total = int(
        db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    )
    offset = (page - 1) * limit
    rows = db.execute(
        base_stmt.order_by(Scan.created_at.desc()).offset(offset).limit(limit)
    ).all()

    items = [
        ScanReportItem(
            scan_id=row.scan_id,
            scan_date=row.scan_date,
            farm_id=row.farm_id,
            farm_name=row.farm_name,
            predicted_disease=row.predicted_disease,
            confidence=row.confidence,
            prediction_status=row.prediction_status,
            scan_status=row.scan_status,
        )
        for row in rows
    ]
    return PaginatedData[ScanReportItem](
        items=items,
        pagination=build_pagination_meta(total=total, page=page, limit=limit),
    )


def get_recommendation_reports(
    db: Session,
    current_user: User,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[RecommendationReportItem]:
    """
    Return the authenticated user's recommendation history with verified details only.

    Unverified sprays or chemical treatments are never presented as verified advice.
    """
    stmt = (
        select(RecommendationHistory)
        .options(joinedload(RecommendationHistory.disease))
        .where(RecommendationHistory.user_id == current_user.id)
        .order_by(RecommendationHistory.created_at.desc())
    )
    histories, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)

    all_treatment_ids: set[uuid.UUID] = set()
    all_spray_ids: set[uuid.UUID] = set()
    all_organic_ids: set[uuid.UUID] = set()

    for h in histories:
        rec_map = h.recommendation_ids or {}
        for tid in rec_map.get("treatment_ids", []):
            all_treatment_ids.add(uuid.UUID(str(tid)))
        for sid in rec_map.get("spray_ids", []):
            all_spray_ids.add(uuid.UUID(str(sid)))
        for oid in rec_map.get("organic_ids", []):
            all_organic_ids.add(uuid.UUID(str(oid)))

    verified_treatments = (
        {
            t.id: t.treatment_overview
            for t in db.scalars(
                select(DiseaseTreatment).where(
                    DiseaseTreatment.id.in_(all_treatment_ids),
                    DiseaseTreatment.is_verified.is_(True),
                )
            ).all()
        }
        if all_treatment_ids
        else {}
    )
    verified_sprays = (
        {
            s.id: f"{s.product_name} ({s.active_ingredient})"
            for s in db.scalars(
                select(SprayRecommendation).where(
                    SprayRecommendation.id.in_(all_spray_ids),
                    SprayRecommendation.is_verified.is_(True),
                    SprayRecommendation.source_reference.is_not(None),
                )
            ).all()
        }
        if all_spray_ids
        else {}
    )
    verified_organics = (
        {
            o.id: o.title
            for o in db.scalars(
                select(OrganicTreatment).where(
                    OrganicTreatment.id.in_(all_organic_ids),
                    OrganicTreatment.is_verified.is_(True),
                )
            ).all()
        }
        if all_organic_ids
        else {}
    )

    items: list[RecommendationReportItem] = []
    for h in histories:
        rec_map = h.recommendation_ids or {}
        t_list = [
            verified_treatments[uuid.UUID(str(tid))]
            for tid in rec_map.get("treatment_ids", [])
            if uuid.UUID(str(tid)) in verified_treatments
        ]
        s_list = [
            verified_sprays[uuid.UUID(str(sid))]
            for sid in rec_map.get("spray_ids", [])
            if uuid.UUID(str(sid)) in verified_sprays
        ]
        o_list = [
            verified_organics[uuid.UUID(str(oid))]
            for oid in rec_map.get("organic_ids", [])
            if uuid.UUID(str(oid)) in verified_organics
        ]

        rec_types: list[str] = []
        if t_list:
            rec_types.append("disease_treatment")
        if s_list:
            rec_types.append("verified_spray")
        if o_list:
            rec_types.append("organic_treatment")
        if rec_map.get("tip_ids"):
            rec_types.append("preventive_tips")

        items.append(
            RecommendationReportItem(
                id=h.id,
                scan_id=h.scan_id,
                disease_name=h.disease.name if h.disease else None,
                recommendation_types=rec_types,
                recommendation_details={
                    "verified_treatments": t_list,
                    "verified_sprays": s_list,
                    "verified_organic_treatments": o_list,
                    "summary_notes": h.summary_notes,
                },
                verification_status=h.recommendation_status,
                created_at=h.created_at,
            )
        )

    return PaginatedData[RecommendationReportItem](items=items, pagination=pagination)

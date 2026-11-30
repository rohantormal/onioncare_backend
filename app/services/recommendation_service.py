"""Business logic for Scan-based Recommendations and Recommendation History."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.models.crop_tip import CropTip
from app.models.disease_treatment import DiseaseTreatment
from app.models.fertilizer_recommendation import FertilizerRecommendation
from app.models.organic_treatment import OrganicTreatment
from app.models.recommendation_history import RecommendationHistory
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.spray_recommendation import SprayRecommendation
from app.models.user import User
from app.schemas.common_schema import PaginatedData
from app.schemas.crop_tip_schema import CropTipResponse
from app.schemas.fertilizer_schema import FertilizerRecommendationResponse
from app.schemas.recommendation_schema import (
    RecommendationHistoryItem,
    ScanRecommendationDiseaseInfo,
    ScanRecommendationsData,
)
from app.services.organic_treatment_service import serialize_organic
from app.services.spray_service import serialize_spray
from app.services.treatment_service import serialize_treatment
from app.utils.exceptions import BadRequestError, NotFoundError
from app.utils.pagination import paginate_select


settings = get_settings()


def _upsert_recommendation_history(
    db: Session,
    user_id: uuid.UUID,
    scan_id: uuid.UUID,
    disease_id: uuid.UUID | None,
    recommendation_ids: dict[str, list[str]],
    recommendation_status: str,
    summary_notes: str,
) -> None:
    """Create or update a single deduplicated RecommendationHistory entry per (user, scan)."""
    existing = db.scalar(
        select(RecommendationHistory).where(
            RecommendationHistory.user_id == user_id,
            RecommendationHistory.scan_id == scan_id,
        )
    )
    if existing is None:
        history = RecommendationHistory(
            user_id=user_id,
            scan_id=scan_id,
            disease_id=disease_id,
            recommendation_ids=recommendation_ids,
            recommendation_status=recommendation_status,
            summary_notes=summary_notes,
        )
        db.add(history)
    else:
        existing.disease_id = disease_id
        existing.recommendation_ids = recommendation_ids
        existing.recommendation_status = recommendation_status
        existing.summary_notes = summary_notes
    db.commit()


def _fetch_localized_preventive_tips(db: Session, preferred_language: str) -> list[CropTip]:
    """Fetch active crop tips matching the user's language, falling back to English if empty."""
    tips = list(
        db.scalars(
            select(CropTip)
            .where(
                CropTip.is_active.is_(True),
                CropTip.language == preferred_language,
            )
            .order_by(CropTip.is_verified.desc(), CropTip.created_at.desc())
            .limit(5)
        ).all()
    )
    if not tips and preferred_language != "English":
        tips = list(
            db.scalars(
                select(CropTip)
                .where(
                    CropTip.is_active.is_(True),
                    CropTip.language == "English",
                )
                .order_by(CropTip.is_verified.desc(), CropTip.created_at.desc())
                .limit(5)
            ).all()
        )
    return tips


def get_scan_recommendations(
    db: Session,
    current_user: User,
    scan_id: uuid.UUID,
) -> ScanRecommendationsData:
    """
    Generate verified recommendations strictly from a user's saved ScanResult.

    - Enforces scan ownership (404 if missing or owned by another user).
    - Never provides definitive chemical sprays for uncertain/low-confidence scans.
    - Returns preventive-only care when the crop is classified as Healthy.
    - Records a deduplicated RecommendationHistory entry.
    """
    scan = db.scalar(
        select(Scan)
        .options(
            joinedload(Scan.farm),
            selectinload(Scan.scan_results).joinedload(ScanResult.disease),
        )
        .where(Scan.id == scan_id, Scan.user_id == current_user.id)
    )
    if scan is None:
        raise NotFoundError(
            message="Scan record not found",
            error_code="RESOURCE_NOT_FOUND",
        )

    if not scan.scan_results or scan.status != "completed":
        raise BadRequestError(
            message="Scan analysis is not completed yet; recommendations are unavailable.",
            error_code="SCAN_ANALYSIS_INCOMPLETE",
        )

    top_result = max(scan.scan_results, key=lambda item: item.confidence_score)
    tips = _fetch_localized_preventive_tips(db, current_user.preferred_language)
    tip_responses = [CropTipResponse.model_validate(tip) for tip in tips]

    uncertain_statuses = {"low_confidence", "invalid_image", "no_leaf_detected", "failed"}
    is_uncertain = (
        top_result.disease is None
        or top_result.prediction_status in uncertain_statuses
        or top_result.confidence_score < settings.AI_CONFIDENCE_THRESHOLD
    )

    if is_uncertain:
        notice = (
            "Scan prediction is uncertain or below the confidence threshold. "
            "No definitive disease-specific chemical recommendation is provided; "
            "please upload a clearer onion leaf image or consult an agronomist."
        )
        rec_ids = {
            "treatment_ids": [],
            "spray_ids": [],
            "fertilizer_ids": [],
            "organic_ids": [],
            "tip_ids": [str(tip.id) for tip in tips],
        }
        _upsert_recommendation_history(
            db=db,
            user_id=current_user.id,
            scan_id=scan.id,
            disease_id=None,
            recommendation_ids=rec_ids,
            recommendation_status="uncertain_scan",
            summary_notes=notice,
        )
        return ScanRecommendationsData(
            scan_id=scan.id,
            recommendation_status="uncertain_scan",
            notice=notice,
            disease=ScanRecommendationDiseaseInfo(
                disease_id=top_result.disease_id,
                name=top_result.disease.name if top_result.disease else None,
                slug=top_result.disease.slug if top_result.disease else None,
                confidence=top_result.confidence_score,
                prediction_status=top_result.prediction_status,
                is_model_prediction=top_result.is_model_prediction,
            ),
            treatment=[],
            spray_recommendations=[],
            fertilizer_recommendations=[],
            organic_treatments=[],
            preventive_tips=tip_responses,
        )

    disease = top_result.disease
    assert disease is not None

    if disease.slug.lower() == "healthy":
        organic_rows = list(
            db.scalars(
                select(OrganicTreatment)
                .options(joinedload(OrganicTreatment.disease))
                .where(
                    OrganicTreatment.is_active.is_(True),
                    OrganicTreatment.is_verified.is_(True),
                    OrganicTreatment.disease_id == disease.id,
                )
                .order_by(OrganicTreatment.title.asc())
            ).all()
        )
        notice = (
            "Crop appears healthy. Follow preventive care and cultural practices; "
            "no disease chemical treatment is required."
        )
        rec_ids = {
            "treatment_ids": [],
            "spray_ids": [],
            "fertilizer_ids": [],
            "organic_ids": [str(item.id) for item in organic_rows],
            "tip_ids": [str(tip.id) for tip in tips],
        }
        _upsert_recommendation_history(
            db=db,
            user_id=current_user.id,
            scan_id=scan.id,
            disease_id=disease.id,
            recommendation_ids=rec_ids,
            recommendation_status="preventive_only",
            summary_notes=notice,
        )
        return ScanRecommendationsData(
            scan_id=scan.id,
            recommendation_status="preventive_only",
            notice=notice,
            disease=ScanRecommendationDiseaseInfo(
                disease_id=disease.id,
                name=disease.name,
                slug=disease.slug,
                confidence=top_result.confidence_score,
                prediction_status=top_result.prediction_status,
                is_model_prediction=top_result.is_model_prediction,
            ),
            treatment=[],
            spray_recommendations=[],
            fertilizer_recommendations=[],
            organic_treatments=[serialize_organic(item) for item in organic_rows],
            preventive_tips=tip_responses,
        )

    treatments = list(
        db.scalars(
            select(DiseaseTreatment)
            .options(joinedload(DiseaseTreatment.disease))
            .where(
                DiseaseTreatment.disease_id == disease.id,
                DiseaseTreatment.is_active.is_(True),
                DiseaseTreatment.is_verified.is_(True),
            )
            .order_by(DiseaseTreatment.created_at.desc())
        ).all()
    )
    sprays = list(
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
    organics = list(
        db.scalars(
            select(OrganicTreatment)
            .options(joinedload(OrganicTreatment.disease))
            .where(
                OrganicTreatment.disease_id == disease.id,
                OrganicTreatment.is_active.is_(True),
                OrganicTreatment.is_verified.is_(True),
            )
            .order_by(OrganicTreatment.title.asc())
        ).all()
    )

    fert_stmt = (
        select(FertilizerRecommendation)
        .options(joinedload(FertilizerRecommendation.fertilizer))
        .where(
            FertilizerRecommendation.is_active.is_(True),
            FertilizerRecommendation.is_verified.is_(True),
        )
    )
    if scan.farm and scan.farm.soil_type:
        fert_stmt = fert_stmt.where(
            (FertilizerRecommendation.soil_type.is_(None))
            | (FertilizerRecommendation.soil_type.ilike(f"%{scan.farm.soil_type}%"))
        )
    fert_recs = list(db.scalars(fert_stmt.limit(5)).all())

    if treatments and sprays:
        rec_status = "verified"
        notice = "Verified disease treatment and spray recommendations matched from PostgreSQL."
    elif treatments or sprays or organics:
        rec_status = "partial"
        notice = (
            "Partial verified guidance available. Verify local product registration "
            "before chemical application."
        )
    else:
        rec_status = "not_verified"
        notice = (
            "No verified treatment or spray record is currently available for this disease. "
            "Please consult a local agricultural officer."
        )

    rec_ids = {
        "treatment_ids": [str(item.id) for item in treatments],
        "spray_ids": [str(item.id) for item in sprays],
        "fertilizer_ids": [str(item.id) for item in fert_recs],
        "organic_ids": [str(item.id) for item in organics],
        "tip_ids": [str(tip.id) for tip in tips],
    }
    _upsert_recommendation_history(
        db=db,
        user_id=current_user.id,
        scan_id=scan.id,
        disease_id=disease.id,
        recommendation_ids=rec_ids,
        recommendation_status=rec_status,
        summary_notes=notice,
    )

    return ScanRecommendationsData(
        scan_id=scan.id,
        recommendation_status=rec_status,
        notice=notice,
        disease=ScanRecommendationDiseaseInfo(
            disease_id=disease.id,
            name=disease.name,
            slug=disease.slug,
            confidence=top_result.confidence_score,
            prediction_status=top_result.prediction_status,
            is_model_prediction=top_result.is_model_prediction,
        ),
        treatment=[serialize_treatment(item) for item in treatments],
        spray_recommendations=[serialize_spray(item) for item in sprays],
        fertilizer_recommendations=[
            FertilizerRecommendationResponse(
                id=item.id,
                fertilizer_id=item.fertilizer_id,
                fertilizer_name=item.fertilizer.name if item.fertilizer else None,
                crop_stage=item.crop_stage,
                soil_type=item.soil_type,
                region=item.region,
                irrigation_method=item.irrigation_method,
                soil_test_required=item.soil_test_required,
                guidance_notes=item.guidance_notes,
                dosage_guidance=item.dosage_guidance,
                source_reference=item.source_reference,
                is_verified=item.is_verified,
                is_active=item.is_active,
                last_verified_at=item.last_verified_at,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
            for item in fert_recs
        ],
        organic_treatments=[serialize_organic(item) for item in organics],
        preventive_tips=tip_responses,
    )


def list_recommendation_history(
    db: Session,
    current_user: User,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[RecommendationHistoryItem]:
    """List deduplicated recommendation history strictly for the authenticated user."""
    stmt = (
        select(RecommendationHistory)
        .options(joinedload(RecommendationHistory.disease))
        .where(RecommendationHistory.user_id == current_user.id)
        .order_by(RecommendationHistory.created_at.desc())
    )
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    serialized = [
        RecommendationHistoryItem(
            id=item.id,
            user_id=item.user_id,
            scan_id=item.scan_id,
            disease_id=item.disease_id,
            disease_name=item.disease.name if item.disease else None,
            recommendation_ids=item.recommendation_ids,
            recommendation_status=item.recommendation_status,
            summary_notes=item.summary_notes,
            created_at=item.created_at,
        )
        for item in items
    ]
    return PaginatedData[RecommendationHistoryItem](
        items=serialized,
        pagination=pagination,
    )

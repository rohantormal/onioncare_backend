"""Service building verified PDF scan and user summary reports."""

from datetime import date, datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.models.crop_tip import CropTip
from app.models.disease_treatment import DiseaseTreatment
from app.models.farm import Farm
from app.models.recommendation_history import RecommendationHistory
from app.models.report import Report
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.spray_recommendation import SprayRecommendation
from app.models.user import User
from app.services import analytics_service, farm_service
from app.utils.exceptions import NotFoundError
from app.utils.pdf_generator import render_scan_report_pdf, render_user_summary_pdf
from app.utils.report_helpers import (
    INVALID_OR_FAILED_PREDICTION_STATUSES,
    VALID_PREDICTION_STATUSES,
    validate_and_resolve_date_bounds,
    verify_owned_farm_if_provided,
)


settings = get_settings()


def generate_scan_pdf_report(
    db: Session,
    current_user: User,
    scan_id: uuid.UUID,
) -> tuple[bytes, str]:
    """
    Generate an individual scan PDF report strictly for the owning farmer.

    Includes only verified treatments and verified spray recommendations,
    clearly marks uncertain predictions, and never exposes internal paths.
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

    top_result = (
        max(scan.scan_results, key=lambda r: r.confidence_score)
        if scan.scan_results
        else None
    )
    disease = top_result.disease if top_result else None

    is_uncertain = (
        scan.status != "completed"
        or top_result is None
        or disease is None
        or top_result.prediction_status in INVALID_OR_FAILED_PREDICTION_STATUSES
        or top_result.prediction_status not in VALID_PREDICTION_STATUSES
        or top_result.confidence_score < settings.AI_CONFIDENCE_THRESHOLD
    )

    uncertainty_notice = None
    treatments_data: list[dict] = []
    sprays_data: list[dict] = []
    treatment_note = None
    spray_note = None
    sources: set[str] = set()

    if is_uncertain:
        uncertainty_notice = (
            "Notice: Prediction is uncertain, incomplete, or below the confidence threshold. "
            "No definitive disease-specific chemical treatment or spray dosage is recommended."
        )
        treatment_note = "Withheld due to uncertain or incomplete scan prediction."
        spray_note = "Withheld due to uncertain or incomplete scan prediction."
    elif disease.slug.lower() == "healthy":
        treatment_note = "Crop classified as Healthy. Follow preventive care tips only."
        spray_note = "No disease spray required for healthy onion foliage."
    else:
        treatments = list(
            db.scalars(
                select(DiseaseTreatment).where(
                    DiseaseTreatment.disease_id == disease.id,
                    DiseaseTreatment.is_active.is_(True),
                    DiseaseTreatment.is_verified.is_(True),
                    DiseaseTreatment.source_reference.is_not(None),
                )
            ).all()
        )
        for tr in treatments:
            if tr.source_reference:
                sources.add(tr.source_reference)
            treatments_data.append(
                {
                    "treatment_overview": tr.treatment_overview,
                    "cultural_management": tr.cultural_management,
                    "sanitation_practices": tr.sanitation_practices,
                    "organic_management_options": tr.organic_management_options,
                    "chemical_treatment_info": tr.chemical_treatment_info,
                    "source_reference": tr.source_reference,
                }
            )

        sprays = list(
            db.scalars(
                select(SprayRecommendation).where(
                    SprayRecommendation.disease_id == disease.id,
                    SprayRecommendation.is_active.is_(True),
                    SprayRecommendation.is_verified.is_(True),
                    SprayRecommendation.source_reference.is_not(None),
                )
            ).all()
        )
        for sp in sprays:
            if sp.source_reference:
                sources.add(sp.source_reference)
            sprays_data.append(
                {
                    "product_name": sp.product_name,
                    "active_ingredient": sp.active_ingredient,
                    "dosage": sp.dosage,
                    "dosage_unit": sp.dosage_unit,
                    "application_method": sp.application_method,
                    "precautions": sp.precautions,
                    "source_reference": sp.source_reference,
                }
            )

    tips = list(
        db.scalars(
            select(CropTip)
            .where(
                CropTip.is_active.is_(True),
                CropTip.language.in_([current_user.preferred_language, "English"]),
            )
            .order_by(CropTip.is_verified.desc(), CropTip.created_at.desc())
            .limit(5)
        ).all()
    )
    tips_data = [
        {
            "title": t.title,
            "description": t.description,
            "category": t.category,
            "language": t.language,
        }
        for t in tips
    ]
    for t in tips:
        if t.is_verified and t.source_reference:
            sources.add(t.source_reference)

    report_id = uuid.uuid4()
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    confidence_display = (
        f"{top_result.confidence_score:.2f} (Model: {top_result.is_model_prediction})"
        if top_result
        else "Unavailable"
    )

    farm_dict = None
    if scan.farm:
        farm_dict = {
            "farm_name": scan.farm.farm_name,
            "location": scan.farm.location or scan.farm.district or scan.farm.state,
            "soil_type": scan.farm.soil_type,
        }

    pdf_bytes = render_scan_report_pdf(
        {
            "report_id": str(report_id),
            "generated_at": generated_at,
            "user_name": current_user.full_name,
            "preferred_language": current_user.preferred_language,
            "farm": farm_dict,
            "scan_id": str(scan.id),
            "scan_date": scan.created_at.strftime("%Y-%m-%d %H:%M UTC"),
            "scan_status": scan.status,
            "predicted_disease": disease.name if disease else "Unavailable / Uncertain",
            "confidence_display": confidence_display,
            "prediction_status": top_result.prediction_status if top_result else "unavailable",
            "uncertainty_notice": uncertainty_notice,
            "image_path": scan.image_path,
            "symptoms": disease.symptoms if disease else "Unavailable",
            "treatments": treatments_data,
            "treatment_unavailable_note": treatment_note,
            "sprays": sprays_data,
            "spray_unavailable_note": spray_note,
            "tips": tips_data,
            "source_references": sorted(sources),
        }
    )

    report_record = Report(
        id=report_id,
        user_id=current_user.id,
        scan_id=scan.id,
        title=f"Scan Report - {disease.name if disease else 'Uncertain'}",
        file_path=f"generated/reports/scan_{scan.id}.pdf",
        file_url=f"/api/v1/reports/scans/{scan.id}/pdf",
    )
    db.add(report_record)
    db.commit()

    return pdf_bytes, f"onioncare_scan_{scan.id}.pdf"


def generate_user_summary_pdf_report(
    db: Session,
    current_user: User,
    start_date: date | None = None,
    end_date: date | None = None,
    farm_id: uuid.UUID | None = None,
) -> tuple[bytes, str]:
    """Generate a complete summary PDF report strictly for the authenticated user."""
    validate_and_resolve_date_bounds(start_date, end_date)
    verify_owned_farm_if_provided(db, current_user.id, farm_id)

    dash = analytics_service.get_dashboard_analytics(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    health_dist = analytics_service.get_health_distribution(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    disease_stats = analytics_service.get_disease_statistics(
        db=db,
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    monthly = analytics_service.get_monthly_analytics(
        db=db,
        user_id=current_user.id,
        farm_id=farm_id,
    )

    farm_stmt = select(Farm).where(Farm.user_id == current_user.id).order_by(Farm.farm_name.asc())
    if farm_id is not None:
        farm_stmt = farm_stmt.where(Farm.id == farm_id)
    user_farms = list(db.scalars(farm_stmt).all())

    farm_stats = [
        farm_service.get_farm_statistics(db, current_user, f.id).model_dump()
        for f in user_farms
    ]

    histories = list(
        db.scalars(
            select(RecommendationHistory)
            .options(joinedload(RecommendationHistory.disease))
            .where(RecommendationHistory.user_id == current_user.id)
            .order_by(RecommendationHistory.created_at.desc())
            .limit(15)
        ).all()
    )
    rec_summary = [
        {
            "created_at": h.created_at.strftime("%Y-%m-%d"),
            "disease_name": h.disease.name if h.disease else None,
            "recommendation_status": h.recommendation_status,
        }
        for h in histories
    ]

    pdf_bytes = render_user_summary_pdf(
        {
            "user_name": current_user.full_name,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "total_scans": dash.total_scans,
            "total_farms": dash.total_farms,
            "health_distribution": health_dist.model_dump(),
            "farm_stats": farm_stats,
            "disease_distribution": [d.model_dump() for d in disease_stats.diseases],
            "monthly_stats": [m.model_dump() for m in monthly],
            "recommendation_summary": rec_summary,
        }
    )

    return pdf_bytes, "onioncare_summary_report.pdf"

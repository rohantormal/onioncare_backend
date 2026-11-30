"""Business logic for Scan Upload, AI Analysis, Result Retrieval, and Scan History."""

from __future__ import annotations

from datetime import date
import logging
from pathlib import Path
import uuid

from fastapi import UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.models.disease import Disease
from app.models.farm import Farm
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.user import User
from app.schemas.common_schema import PaginatedData
from app.schemas.scan_result_schema import ScanAnalysisData
from app.schemas.scan_schema import ScanHistoryItem, ScanUploadData
from app.services.ai_service import ADVISORY_DISCLAIMER, UNCERTAIN_DISCLAIMER, analyze_leaf_image
from app.services.notification_service import create_scan_notification
from app.utils.exceptions import AppException, BadRequestError, ConflictError, NotFoundError
from app.utils.file_storage import (
    delete_local_scan_image_if_exists,
    resolve_local_scan_image_path,
    save_scan_image,
)
from app.utils.image_validator import validate_uploaded_image
from app.utils.pagination import paginate_select
from app.utils.report_helpers import validate_and_resolve_date_bounds, verify_owned_farm_if_provided

logger = logging.getLogger(__name__)


def _match_disease_record(db: Session, predicted_class: str | None) -> Disease | None:
    """Resolve an active Disease row by case-insensitive name or slug."""
    if not predicted_class:
        return None
    name_norm = predicted_class.strip().lower()
    slug_norm = name_norm.replace(" ", "-")
    return db.scalar(
        select(Disease).where(
            or_(
                func.lower(Disease.name) == name_norm,
                func.lower(Disease.slug) == slug_norm,
            )
        )
    )


def _build_scan_analysis_data(scan: Scan, scan_result: ScanResult) -> ScanAnalysisData:
    """Convert ORM Scan + ScanResult into structured API response data."""
    settings = get_settings()
    raw = scan_result.raw_prediction or {}
    disease_name = scan_result.disease.name if scan_result.disease is not None else raw.get("predicted_class")
    if scan_result.prediction_status in {"invalid_image", "no_leaf_detected", "failed"}:
        disease_name = None

    is_uncertain = (
        scan_result.prediction_status in {"low_confidence", "invalid_image", "no_leaf_detected", "failed"}
        or scan_result.confidence_score < settings.AI_CONFIDENCE_THRESHOLD
    )
    details = {
        key: value
        for key, value in raw.items()
        if key in {"provider", "model_used", "observed_symptoms", "reasoning", "probabilities", "blur_score", "is_blurry", "quality_warning", "reason"}
    }
    return ScanAnalysisData(
        scan_id=scan.id,
        disease_id=scan_result.disease_id,
        prediction=disease_name,
        confidence=round(float(scan_result.confidence_score), 4),
        status=scan.status,
        prediction_status=scan_result.prediction_status,
        is_model_prediction=scan_result.is_model_prediction,
        model_version=scan.model_version,
        is_uncertain=is_uncertain,
        disclaimer=UNCERTAIN_DISCLAIMER if is_uncertain else ADVISORY_DISCLAIMER,
        details=details or None,
        analyzed_at=scan_result.created_at,
    )


async def upload_scan(
    db: Session,
    current_user: User,
    file: UploadFile,
    farm_id: uuid.UUID | None = None,
) -> ScanUploadData:
    """Validate uploaded onion leaf image, save sanitized bytes, and persist a Scan record."""
    verify_owned_farm_if_provided(db=db, user_id=current_user.id, farm_id=farm_id)

    settings = get_settings()
    raw_bytes = await file.read(settings.max_upload_size_bytes + 1)
    validated = validate_uploaded_image(
        raw_bytes=raw_bytes,
        filename=file.filename,
        content_type=file.content_type,
    )

    scan_id = uuid.uuid4()
    stored = save_scan_image(
        user_id=current_user.id,
        scan_id=scan_id,
        file_bytes=validated.sanitized_jpeg_bytes,
        extension="jpg",
    )

    scan = Scan(
        id=scan_id,
        user_id=current_user.id,
        farm_id=farm_id,
        image_path=stored.relative_path,
        image_url=stored.public_url,
        image_size=len(validated.sanitized_jpeg_bytes),
        image_format=validated.image_format,
        status="uploaded",
        model_version=None,
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)

    quality_warning: str | None = None
    if validated.is_blank:
        quality_warning = "Image appears blank or uniform. Upload a clear onion leaf photo."
    elif validated.is_blurry:
        quality_warning = "Image appears slightly blurry. Capture a sharper daylight photo for best accuracy."

    return ScanUploadData(
        scan_id=scan.id,
        farm_id=scan.farm_id,
        image_url=scan.image_url,
        image_size=scan.image_size,
        image_format=scan.image_format,
        status=scan.status,
        quality_warning=quality_warning,
        created_at=scan.created_at,
    )


def _latest_scan_result(scan: Scan) -> ScanResult | None:
    """Return the latest ScanResult attached to a Scan, if any."""
    if not scan.scan_results:
        return None
    return max(scan.scan_results, key=lambda r: r.created_at)


def analyze_scan(
    db: Session,
    current_user: User,
    scan_id: uuid.UUID,
) -> ScanAnalysisData:
    """Run AI disease classification for an uploaded scan belonging to the authenticated user."""
    scan = db.scalar(
        select(Scan)
        .where(Scan.id == scan_id, Scan.user_id == current_user.id)
        .with_for_update()
    )
    if scan is None:
        raise NotFoundError(
            message="Scan not found",
            error_code="SCAN_NOT_FOUND",
        )

    if scan.status == "processing":
        raise ConflictError(
            message="Scan analysis is already in progress.",
            error_code="SCAN_ALREADY_PROCESSING",
        )

    existing_before = db.scalar(
        select(ScanResult)
        .options(joinedload(ScanResult.disease))
        .where(ScanResult.scan_id == scan.id)
    )
    if scan.status == "completed" and existing_before is not None:
        return _build_scan_analysis_data(scan, existing_before)

    scan.status = "processing"
    db.commit()

    try:
        image_bytes = _read_scan_bytes(scan.image_path)
        ai_result = analyze_leaf_image(image_bytes=image_bytes, mime_type="image/jpeg")
        matched_disease = _match_disease_record(db, ai_result.predicted_class)

        raw_payload = dict(ai_result.raw_prediction)
        if ai_result.details:
            raw_payload.update(
                {
                    k: v
                    for k, v in ai_result.details.items()
                    if k in {"blur_score", "is_blurry", "quality_warning"}
                }
            )

        existing_result = db.scalar(select(ScanResult).where(ScanResult.scan_id == scan.id))
        if existing_result is None:
            scan_result = ScanResult(
                scan_id=scan.id,
                disease_id=matched_disease.id if matched_disease is not None else None,
                confidence_score=ai_result.confidence_score,
                is_model_prediction=ai_result.is_model_prediction,
                prediction_status=ai_result.prediction_status,
                raw_prediction=raw_payload,
            )
            db.add(scan_result)
        else:
            existing_result.disease_id = matched_disease.id if matched_disease is not None else None
            existing_result.confidence_score = ai_result.confidence_score
            existing_result.is_model_prediction = ai_result.is_model_prediction
            existing_result.prediction_status = ai_result.prediction_status
            existing_result.raw_prediction = raw_payload
            scan_result = existing_result

        scan.status = "completed"
        scan.model_version = ai_result.model_version
        db.commit()
        db.refresh(scan)
        db.refresh(scan_result)

        # Ensure disease relationship is loaded cleanly before notification dispatch
        if scan_result.disease_id is not None and scan_result.disease is None:
            db.refresh(scan_result, attribute_names=["disease"])

        try:
            create_scan_notification(db=db, user=current_user, scan=scan, scan_result=scan_result)
        except Exception as exc:
            logger.warning("Failed to dispatch scan notification for %s: %s", scan.id, type(exc).__name__)

        return _build_scan_analysis_data(scan, scan_result)

    except AppException:
        db.rollback()
        failed_scan = db.scalar(select(Scan).where(Scan.id == scan_id))
        if failed_scan is not None:
            failed_scan.status = "failed"
            db.commit()
        raise
    except Exception as exc:
        db.rollback()
        failed_scan = db.scalar(select(Scan).where(Scan.id == scan_id))
        if failed_scan is not None:
            failed_scan.status = "failed"
            db.commit()
        raise AppException(
            message=f"Failed to analyze scan image: {type(exc).__name__}",
            error_code="MODEL_INFERENCE_FAILED",
            status_code=500,
        ) from exc


def _read_scan_bytes(stored_path: str) -> bytes:
    """Load stored scan bytes from local storage backend."""
    settings = get_settings()
    if settings.STORAGE_BACKEND == "local":
        return resolve_local_scan_image_path(stored_path).read_bytes()
    raise AppException(
        message="Remote storage image download is not configured in this environment.",
        error_code="STORAGE_BACKEND_UNSUPPORTED",
        status_code=501,
    )


def get_scan_result(
    db: Session,
    current_user: User,
    scan_id: uuid.UUID,
) -> ScanAnalysisData:
    """Return the persisted AI analysis result for an owned scan."""
    scan = db.scalar(
        select(Scan)
        .options(selectinload(Scan.scan_results).joinedload(ScanResult.disease))
        .where(Scan.id == scan_id, Scan.user_id == current_user.id)
    )
    if scan is None:
        raise NotFoundError(
            message="Scan not found",
            error_code="SCAN_NOT_FOUND",
        )

    latest_result = _latest_scan_result(scan)
    if latest_result is None:
        if scan.status in {"uploaded", "processing"}:
            raise BadRequestError(
                message="Scan has not been analyzed yet. Call /analyze first.",
                error_code="SCAN_NOT_ANALYZED",
            )
        raise AppException(
            message="Scan analysis did not complete successfully.",
            error_code="SCAN_ANALYSIS_FAILED",
            status_code=400,
        )

    return _build_scan_analysis_data(scan, latest_result)


def get_owned_scan_image_file(
    db: Session,
    current_user: User,
    scan_id: uuid.UUID,
) -> tuple[Path, str]:
    """Verify scan ownership and resolve local scan image file path safely."""
    scan = db.scalar(
        select(Scan).where(Scan.id == scan_id, Scan.user_id == current_user.id)
    )
    if scan is None:
        raise NotFoundError(
            message="Scan not found",
            error_code="SCAN_NOT_FOUND",
        )

    file_path = resolve_local_scan_image_path(scan.image_path)
    ext = file_path.suffix.lower()
    media_type = {
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(ext, "image/jpeg")
    return file_path, media_type


def _to_history_item(scan: Scan) -> ScanHistoryItem:
    res = _latest_scan_result(scan)
    disease_name: str | None = None
    if res is not None:
        if res.disease is not None:
            disease_name = res.disease.name
        elif res.raw_prediction and res.prediction_status not in {"invalid_image", "no_leaf_detected", "failed"}:
            disease_name = res.raw_prediction.get("predicted_class")

    return ScanHistoryItem(
        scan_id=scan.id,
        farm_id=scan.farm_id,
        farm_name=scan.farm.farm_name if scan.farm is not None else None,
        image_url=scan.image_url,
        status=scan.status,
        disease_name=disease_name,
        confidence_score=res.confidence_score if res is not None else None,
        prediction_status=res.prediction_status if res is not None else None,
        is_model_prediction=res.is_model_prediction if res is not None else None,
        model_version=scan.model_version,
        created_at=scan.created_at,
    )


def list_scan_history(
    db: Session,
    current_user: User,
    farm_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    disease_id: uuid.UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[ScanHistoryItem]:
    """Return paginated scan history owned strictly by the authenticated user."""
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    if farm_id is not None:
        verify_owned_farm_if_provided(db=db, user_id=current_user.id, farm_id=farm_id)

    stmt = (
        select(Scan)
        .options(
            joinedload(Scan.farm),
            selectinload(Scan.scan_results).joinedload(ScanResult.disease),
        )
        .where(Scan.user_id == current_user.id)
    )

    if farm_id is not None:
        stmt = stmt.where(Scan.farm_id == farm_id)
    if status_filter and status_filter.strip():
        stmt = stmt.where(Scan.status == status_filter.strip().lower())
    if disease_id is not None:
        stmt = stmt.where(
            Scan.id.in_(select(ScanResult.scan_id).where(ScanResult.disease_id == disease_id))
        )
    if start_dt is not None:
        stmt = stmt.where(Scan.created_at >= start_dt)
    if end_dt is not None:
        stmt = stmt.where(Scan.created_at < end_dt)

    stmt = stmt.order_by(Scan.created_at.desc())
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[ScanHistoryItem](
        items=[_to_history_item(scan) for scan in items],
        pagination=pagination,
    )


def get_scan_history_detail(
    db: Session,
    current_user: User,
    scan_id: uuid.UUID,
) -> ScanHistoryItem:
    """Fetch detailed scan history entry for an owned scan."""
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
            message="Scan not found",
            error_code="SCAN_NOT_FOUND",
        )
    return _to_history_item(scan)


def delete_scan_history(
    db: Session,
    current_user: User,
    scan_id: uuid.UUID,
) -> None:
    """Delete an owned scan record and clean up its local image file."""
    scan = db.scalar(
        select(Scan).where(Scan.id == scan_id, Scan.user_id == current_user.id)
    )
    if scan is None:
        raise NotFoundError(
            message="Scan not found",
            error_code="SCAN_NOT_FOUND",
        )

    stored_path = scan.image_path
    db.delete(scan)
    db.commit()
    delete_local_scan_image_if_exists(stored_path)

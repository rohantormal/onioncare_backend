"""Protected FastAPI routes for Scan/Recommendation Reports and PDF Downloads."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.report_schema import (
    RecommendationReportListApiResponse,
    ScanReportListApiResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import pdf_report_service, report_service
from app.utils.dependencies import get_current_active_user


router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
    responses={
        400: {"model": ErrorResponse, "description": "Invalid filter or date range"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        404: {"model": ErrorResponse, "description": "Resource not found"},
    },
)


@router.get(
    "/scans",
    response_model=ScanReportListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get paginated date-wise scan reports",
)
def get_scan_reports(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    farm_id: uuid.UUID | None = Query(default=None, description="Filter by owned farm UUID"),
    disease_id: uuid.UUID | None = Query(default=None, description="Filter by predicted disease UUID"),
    prediction_status: str | None = Query(default=None, description="Filter by prediction status"),
    scan_status: str | None = Query(default=None, description="Filter by scan lifecycle status"),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ScanReportListApiResponse:
    """Return paginated date-wise scan records strictly for the authenticated user."""
    data = report_service.get_scan_reports(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
        disease_id=disease_id,
        prediction_status=prediction_status,
        scan_status=scan_status,
        page=page,
        limit=limit,
    )
    return ScanReportListApiResponse(data=data)


@router.get(
    "/recommendations",
    response_model=RecommendationReportListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user's recommendation history report",
)
def get_recommendation_reports(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RecommendationReportListApiResponse:
    """Return paginated recommendation history with verified agricultural details."""
    data = report_service.get_recommendation_reports(
        db=db,
        current_user=current_user,
        page=page,
        limit=limit,
    )
    return RecommendationReportListApiResponse(data=data)


@router.get(
    "/scans/{scan_id}/pdf",
    status_code=status.HTTP_200_OK,
    summary="Download PDF diagnostic report for a scan",
    responses={
        200: {"content": {"application/pdf": {}}, "description": "PDF file download"},
    },
)
def download_scan_pdf(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and download a ReportLab PDF diagnostic report for an owned scan."""
    pdf_bytes, filename = pdf_report_service.generate_scan_pdf_report(
        db=db,
        current_user=current_user,
        scan_id=scan_id,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/summary/pdf",
    status_code=status.HTTP_200_OK,
    summary="Download complete farmer analytics summary PDF",
    responses={
        200: {"content": {"application/pdf": {}}, "description": "PDF file download"},
    },
)
def download_summary_pdf(
    start_date: date | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    farm_id: uuid.UUID | None = Query(default=None, description="Optional owned farm UUID"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and download a complete user analytics summary PDF."""
    pdf_bytes, filename = pdf_report_service.generate_user_summary_pdf_report(
        db=db,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        farm_id=farm_id,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

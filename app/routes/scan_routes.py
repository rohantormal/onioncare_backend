"""API routes for onion leaf image upload, AI disease analysis, results, and image retrieval."""

import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.scan_result_schema import ScanAnalysisApiResponse
from app.schemas.scan_schema import ScanUploadApiResponse
from app.services import scan_service
from app.utils.dependencies import get_current_active_user

router = APIRouter(prefix="/scans", tags=["Scans & AI Detection"])


@router.post(
    "/upload",
    response_model=ScanUploadApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload onion leaf image",
)
async def upload_scan(
    file: UploadFile = File(...),
    farm_id: uuid.UUID | None = Form(default=None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ScanUploadApiResponse:
    """Validate and securely store an onion leaf photo for AI disease detection."""
    data = await scan_service.upload_scan(
        db=db,
        current_user=current_user,
        file=file,
        farm_id=farm_id,
    )
    return ScanUploadApiResponse(
        success=True,
        message="Onion leaf image uploaded successfully",
        data=data,
    )


@router.post(
    "/{scan_id}/analyze",
    response_model=ScanAnalysisApiResponse,
    summary="Analyze uploaded scan with AI vision",
)
def analyze_scan(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ScanAnalysisApiResponse:
    """Run AI disease classification on an uploaded scan owned by the user."""
    data = scan_service.analyze_scan(db=db, current_user=current_user, scan_id=scan_id)
    message = (
        "Scan completed with low confidence or unclear leaf visibility"
        if data.is_uncertain
        else "Scan analyzed successfully"
    )
    return ScanAnalysisApiResponse(
        success=True,
        message=message,
        data=data,
    )


@router.get(
    "/{scan_id}/result",
    response_model=ScanAnalysisApiResponse,
    summary="Get scan AI detection result",
)
def get_scan_result(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ScanAnalysisApiResponse:
    """Retrieve stored AI disease prediction and confidence metrics for a scan."""
    data = scan_service.get_scan_result(db=db, current_user=current_user, scan_id=scan_id)
    return ScanAnalysisApiResponse(
        success=True,
        message="Scan result retrieved successfully",
        data=data,
    )


@router.get(
    "/{scan_id}/image",
    summary="Download/view uploaded scan image",
    response_class=FileResponse,
)
def get_scan_image(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Stream the sanitized onion leaf image to its authenticated owner."""
    file_path, media_type = scan_service.get_owned_scan_image_file(
        db=db,
        current_user=current_user,
        scan_id=scan_id,
    )
    return FileResponse(
        path=file_path,
        media_type=media_type,
        headers={"Cache-Control": "private, no-store"},
    )

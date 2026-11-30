"""API routes for user-isolated onion leaf scan history."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth_schema import MessageResponse
from app.schemas.scan_schema import ScanHistoryDetailApiResponse, ScanHistoryListApiResponse
from app.services import scan_service
from app.utils.dependencies import get_current_active_user

router = APIRouter(prefix="/history", tags=["Scan History"])


@router.get(
    "",
    response_model=ScanHistoryListApiResponse,
    summary="List user scan history",
)
def list_history(
    farm_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    disease_id: uuid.UUID | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ScanHistoryListApiResponse:
    """List paginated onion leaf scan history owned by the authenticated user."""
    data = scan_service.list_scan_history(
        db=db,
        current_user=current_user,
        farm_id=farm_id,
        status_filter=status_filter,
        disease_id=disease_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        limit=limit,
    )
    return ScanHistoryListApiResponse(
        success=True,
        message="Scan history retrieved successfully",
        data=data,
    )


@router.get(
    "/{scan_id}",
    response_model=ScanHistoryDetailApiResponse,
    summary="Get scan history detail",
)
def get_history_detail(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ScanHistoryDetailApiResponse:
    """Retrieve a single scan history item owned by the authenticated user."""
    item = scan_service.get_scan_history_detail(
        db=db,
        current_user=current_user,
        scan_id=scan_id,
    )
    return ScanHistoryDetailApiResponse(
        success=True,
        message="Scan details retrieved successfully",
        data=item,
    )


@router.delete(
    "/{scan_id}",
    response_model=MessageResponse,
    summary="Delete scan history record",
)
def delete_history(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete an owned scan record and remove its local stored image."""
    scan_service.delete_scan_history(
        db=db,
        current_user=current_user,
        scan_id=scan_id,
    )
    return MessageResponse(
        success=True,
        message="Scan history record deleted successfully",
    )

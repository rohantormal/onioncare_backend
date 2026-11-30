"""Business logic for Farm CRUD operations and Farm scan statistics."""

from datetime import datetime, timezone
from typing import Literal
import uuid

from sqlalchemy import distinct, func, or_, select
from sqlalchemy.orm import Session

from app.models.disease import Disease
from app.models.farm import Farm
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.user import User
from app.schemas.common_schema import PaginatedData
from app.schemas.farm_schema import (
    FarmCreate,
    FarmDiseaseBreakdownItem,
    FarmResponse,
    FarmStatisticsData,
    FarmUpdate,
)
from app.utils.exceptions import BadRequestError, NotFoundError
from app.utils.pagination import paginate_select


def _get_owned_farm(db: Session, user_id: uuid.UUID, farm_id: uuid.UUID) -> Farm:
    """Fetch a farm owned by `user_id` or raise 404 RESOURCE_NOT_FOUND."""
    farm = db.scalar(
        select(Farm).where(Farm.id == farm_id, Farm.user_id == user_id)
    )
    if farm is None:
        raise NotFoundError(
            message="Farm not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return farm


def create_farm(db: Session, current_user: User, payload: FarmCreate) -> Farm:
    """Create a new farm record owned by the authenticated user."""
    farm = Farm(
        user_id=current_user.id,
        farm_name=payload.farm_name,
        location=payload.location,
        village=payload.village,
        district=payload.district,
        state=payload.state,
        area=payload.area,
        area_unit=payload.area_unit,
        soil_type=payload.soil_type,
    )
    db.add(farm)
    db.commit()
    db.refresh(farm)
    return farm


def list_farms(
    db: Session,
    current_user: User,
    page: int = 1,
    limit: int = 10,
    search: str | None = None,
    sort_order: Literal["asc", "desc"] = "desc",
) -> PaginatedData[FarmResponse]:
    """List farms belonging only to the authenticated user with search and pagination."""
    stmt = select(Farm).where(Farm.user_id == current_user.id)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Farm.farm_name.ilike(pattern),
                Farm.location.ilike(pattern),
                Farm.village.ilike(pattern),
                Farm.district.ilike(pattern),
                Farm.state.ilike(pattern),
            )
        )

    order_col = Farm.created_at.asc() if sort_order == "asc" else Farm.created_at.desc()
    stmt = stmt.order_by(order_col, Farm.id.asc())

    farms, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[FarmResponse](
        items=[FarmResponse.model_validate(item) for item in farms],
        pagination=pagination,
    )


def get_farm_by_id(
    db: Session,
    current_user: User,
    farm_id: uuid.UUID,
) -> Farm:
    """Return a single farm belonging to the authenticated user."""
    return _get_owned_farm(db=db, user_id=current_user.id, farm_id=farm_id)


def update_farm(
    db: Session,
    current_user: User,
    farm_id: uuid.UUID,
    payload: FarmUpdate,
) -> Farm:
    """Update permitted fields of a farm owned by the authenticated user."""
    farm = _get_owned_farm(db=db, user_id=current_user.id, farm_id=farm_id)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(farm, field, value)
    farm.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(farm)
    return farm


def delete_farm(
    db: Session,
    current_user: User,
    farm_id: uuid.UUID,
) -> None:
    """
    Delete a farm owned by the authenticated user if no historical scans reference it.

    Protects historical scan records by returning a clear validation error when
    scans are linked to the farm.
    """
    farm = _get_owned_farm(db=db, user_id=current_user.id, farm_id=farm_id)
    scan_count = int(
        db.scalar(select(func.count(Scan.id)).where(Scan.farm_id == farm.id)) or 0
    )
    if scan_count > 0:
        raise BadRequestError(
            message="Cannot delete farm because historical scan records reference it.",
            error_code="FARM_HAS_SCANS",
            details={"referenced_scans": scan_count},
        )

    db.delete(farm)
    db.commit()


def get_farm_statistics(
    db: Session,
    current_user: User,
    farm_id: uuid.UUID,
) -> FarmStatisticsData:
    """Compute scan counts and disease breakdown for an owned farm from PostgreSQL."""
    farm = _get_owned_farm(db=db, user_id=current_user.id, farm_id=farm_id)

    total_scans, latest_scan_date = db.execute(
        select(func.count(Scan.id), func.max(Scan.created_at)).where(
            Scan.farm_id == farm.id,
            Scan.user_id == current_user.id,
        )
    ).one()

    breakdown_rows = db.execute(
        select(
            Disease.id,
            Disease.name,
            Disease.slug,
            func.count(distinct(Scan.id)).label("scan_count"),
        )
        .select_from(Scan)
        .join(ScanResult, ScanResult.scan_id == Scan.id)
        .join(Disease, Disease.id == ScanResult.disease_id)
        .where(
            Scan.farm_id == farm.id,
            Scan.user_id == current_user.id,
            ScanResult.disease_id.is_not(None),
        )
        .group_by(Disease.id, Disease.name, Disease.slug)
        .order_by(func.count(distinct(Scan.id)).desc(), Disease.name.asc())
    ).all()

    healthy_scans = 0
    disease_detected_scans = 0
    disease_breakdown: list[FarmDiseaseBreakdownItem] = []

    for disease_id, disease_name, slug, count in breakdown_rows:
        int_count = int(count)
        if slug == "healthy":
            healthy_scans += int_count
        else:
            disease_detected_scans += int_count
        disease_breakdown.append(
            FarmDiseaseBreakdownItem(
                disease_id=disease_id,
                disease_name=disease_name,
                slug=slug,
                count=int_count,
            )
        )

    return FarmStatisticsData(
        farm_id=farm.id,
        farm_name=farm.farm_name,
        area=farm.area,
        area_unit=farm.area_unit,
        total_scans=int(total_scans or 0),
        healthy_scans=healthy_scans,
        disease_detected_scans=disease_detected_scans,
        latest_scan_date=latest_scan_date,
        statistics_available=True,
        disease_breakdown=disease_breakdown,
    )

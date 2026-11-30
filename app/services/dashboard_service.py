"""Business logic for aggregating Farmer Dashboard data from PostgreSQL."""

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.crop_tip import CropTip
from app.models.disease import Disease
from app.models.farm import Farm
from app.models.notification import Notification
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.user import User
from app.schemas.dashboard_schema import (
    DashboardCropTipItem,
    DashboardData,
    DashboardFarmerSummary,
    DashboardNotificationItem,
    DashboardRecentScanItem,
    DashboardStatistics,
)


def get_dashboard_data(db: Session, current_user: User) -> DashboardData:
    """
    Aggregate dashboard statistics, recent scans, notifications, and crop tips
    strictly for the authenticated farmer without N+1 queries.
    """
    total_farms = int(
        db.scalar(select(func.count(Farm.id)).where(Farm.user_id == current_user.id)) or 0
    )
    total_scans = int(
        db.scalar(select(func.count(Scan.id)).where(Scan.user_id == current_user.id)) or 0
    )

    classification_rows = db.execute(
        select(
            (Disease.slug == "healthy").label("is_healthy"),
            func.count(distinct(Scan.id)).label("scan_count"),
        )
        .select_from(Scan)
        .join(ScanResult, ScanResult.scan_id == Scan.id)
        .join(Disease, Disease.id == ScanResult.disease_id)
        .where(
            Scan.user_id == current_user.id,
            ScanResult.disease_id.is_not(None),
        )
        .group_by(Disease.slug == "healthy")
    ).all()

    healthy_scans = 0
    disease_detected = 0
    for is_healthy, scan_count in classification_rows:
        if is_healthy:
            healthy_scans = int(scan_count)
        else:
            disease_detected = int(scan_count)

    recent_scan_rows = list(
        db.scalars(
            select(Scan)
            .options(
                joinedload(Scan.farm),
                selectinload(Scan.scan_results).joinedload(ScanResult.disease),
            )
            .where(Scan.user_id == current_user.id)
            .order_by(Scan.created_at.desc())
            .limit(5)
        ).all()
    )

    recent_scans: list[DashboardRecentScanItem] = []
    for scan in recent_scan_rows:
        top_result = (
            max(scan.scan_results, key=lambda r: r.confidence_score)
            if scan.scan_results
            else None
        )
        recent_scans.append(
            DashboardRecentScanItem(
                id=scan.id,
                farm_id=scan.farm_id,
                farm_name=scan.farm.farm_name if scan.farm else None,
                image_url=scan.image_url,
                status=scan.status,
                disease_name=(
                    top_result.disease.name
                    if top_result and top_result.disease
                    else None
                ),
                confidence_score=(
                    top_result.confidence_score if top_result else None
                ),
                created_at=scan.created_at,
            )
        )

    recent_notifications = [
        DashboardNotificationItem.model_validate(item)
        for item in db.scalars(
            select(Notification)
            .where(Notification.user_id == current_user.id)
            .order_by(Notification.created_at.desc())
            .limit(5)
        ).all()
    ]

    crop_tips = [
        DashboardCropTipItem.model_validate(tip)
        for tip in db.scalars(
            select(CropTip)
            .where(
                CropTip.is_active.is_(True),
                CropTip.language == current_user.preferred_language,
            )
            .order_by(CropTip.created_at.desc())
            .limit(5)
        ).all()
    ]

    return DashboardData(
        farmer=DashboardFarmerSummary.model_validate(current_user),
        statistics=DashboardStatistics(
            total_farms=total_farms,
            total_scans=total_scans,
            healthy_scans=healthy_scans,
            disease_detected=disease_detected,
        ),
        recent_scans=recent_scans,
        recent_notifications=recent_notifications,
        crop_tips=crop_tips,
    )

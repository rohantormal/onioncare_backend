"""PostgreSQL aggregation service for Farmer and Admin Analytics APIs."""

from datetime import date, datetime, timezone
import uuid

from sqlalchemy import Date, and_, case, cast, extract, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.models.disease import Disease
from app.models.farm import Farm
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.user import User
from app.schemas.analytics_schema import (
    AdminPlatformDashboardData,
    AdminUsersAnalyticsData,
    AdminUserSummaryItem,
    AnalyticsDashboardData,
    AnalyticsDiseaseSummary,
    ConfidenceAnalyticsData,
    ConfidenceBucketItem,
    DiseaseDateCountItem,
    DiseaseStatisticsData,
    DiseaseStatItem,
    FarmAnalyticsData,
    FarmAnalyticsFarmInfo,
    HealthDistributionData,
    MonthlyAnalyticsItem,
    MonthlyDiseaseCountItem,
    WeeklyAnalyticsData,
    WeeklyAnalyticsItem,
)
from app.schemas.dashboard_schema import DashboardRecentScanItem
from app.utils.exceptions import NotFoundError
from app.utils.report_helpers import (
    INVALID_OR_FAILED_PREDICTION_STATUSES,
    VALID_PREDICTION_STATUSES,
    WEEK_DEFINITION,
    safe_percentage,
    validate_and_resolve_date_bounds,
    verify_owned_farm_if_provided,
)


settings = get_settings()


def _top_result_subquery():
    """Return a PostgreSQL DISTINCT ON subquery selecting the primary prediction per scan."""
    return (
        select(
            ScanResult.scan_id.label("scan_id"),
            ScanResult.disease_id.label("disease_id"),
            ScanResult.confidence_score.label("confidence_score"),
            ScanResult.prediction_status.label("prediction_status"),
            ScanResult.is_model_prediction.label("is_model_prediction"),
        )
        .ext(distinct_on(ScanResult.scan_id))
        .order_by(
            ScanResult.scan_id,
            ScanResult.confidence_score.desc(),
            ScanResult.created_at.desc(),
        )
        .subquery("top_scan_result")
    )


def _scan_filter_conditions(
    user_id: uuid.UUID | None,
    start_dt: datetime | None,
    end_dt: datetime | None,
    farm_id: uuid.UUID | None,
) -> list:
    """Build reusable SQLAlchemy filter clauses on `Scan`."""
    conditions = []
    if user_id is not None:
        conditions.append(Scan.user_id == user_id)
    if start_dt is not None:
        conditions.append(Scan.created_at >= start_dt)
    if end_dt is not None:
        conditions.append(Scan.created_at < end_dt)
    if farm_id is not None:
        conditions.append(Scan.farm_id == farm_id)
    return conditions


def _classification_expressions(top_sq):
    """Build mutually exclusive SQL expressions for healthy, diseased, and uncertain scans."""
    threshold = settings.AI_CONFIDENCE_THRESHOLD
    valid_confident = and_(
        Scan.status == "completed",
        top_sq.c.prediction_status.in_(tuple(VALID_PREDICTION_STATUSES)),
        top_sq.c.confidence_score >= threshold,
        Disease.id.is_not(None),
    )
    is_healthy = and_(valid_confident, Disease.slug == "healthy")
    is_diseased = and_(valid_confident, Disease.slug != "healthy")
    is_uncertain = and_(
        Scan.status == "completed",
        or_(
            top_sq.c.prediction_status.is_(None),
            ~top_sq.c.prediction_status.in_(tuple(INVALID_OR_FAILED_PREDICTION_STATUSES)),
        ),
        ~valid_confident,
    )
    return valid_confident, is_healthy, is_diseased, is_uncertain


def _to_recent_scan_item(scan: Scan) -> DashboardRecentScanItem:
    """Convert an eager-loaded Scan into DashboardRecentScanItem."""
    top_result = (
        max(scan.scan_results, key=lambda r: r.confidence_score)
        if scan.scan_results
        else None
    )
    return DashboardRecentScanItem(
        id=scan.id,
        farm_id=scan.farm_id,
        farm_name=scan.farm.farm_name if scan.farm else None,
        image_url=scan.image_url,
        status=scan.status,
        disease_name=(
            top_result.disease.name if top_result and top_result.disease else None
        ),
        confidence_score=top_result.confidence_score if top_result else None,
        created_at=scan.created_at,
    )


def _fetch_disease_distribution(
    db: Session,
    conditions: list,
    limit: int | None = None,
) -> list[AnalyticsDiseaseSummary]:
    """Aggregate confirmed non-healthy disease counts in PostgreSQL."""
    top_sq = _top_result_subquery()
    _, _, is_diseased, _ = _classification_expressions(top_sq)

    stmt = (
        select(
            Disease.id,
            Disease.name,
            Disease.slug,
            func.count(Scan.id).label("cnt"),
        )
        .select_from(Scan)
        .join(top_sq, top_sq.c.scan_id == Scan.id)
        .join(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions, is_diseased)
        .group_by(Disease.id, Disease.name, Disease.slug)
        .order_by(func.count(Scan.id).desc(), Disease.name.asc())
    )
    if limit is not None:
        stmt = stmt.limit(limit)

    return [
        AnalyticsDiseaseSummary(
            disease_id=row.id,
            disease_name=row.name,
            slug=row.slug,
            count=int(row.cnt),
        )
        for row in db.execute(stmt).all()
    ]


def get_dashboard_analytics(
    db: Session,
    current_user: User,
    start_date: date | None = None,
    end_date: date | None = None,
    farm_id: uuid.UUID | None = None,
) -> AnalyticsDashboardData:
    """Compute dashboard analytics strictly for the authenticated farmer."""
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    verify_owned_farm_if_provided(db, current_user.id, farm_id)
    conditions = _scan_filter_conditions(current_user.id, start_dt, end_dt, farm_id)

    top_sq = _top_result_subquery()
    _, is_healthy, is_diseased, is_uncertain = _classification_expressions(top_sq)

    counts = db.execute(
        select(
            func.count(Scan.id).label("total_scans"),
            func.coalesce(func.sum(case((is_healthy, 1), else_=0)), 0).label("healthy"),
            func.coalesce(func.sum(case((is_diseased, 1), else_=0)), 0).label("diseased"),
            func.coalesce(func.sum(case((is_uncertain, 1), else_=0)), 0).label("uncertain"),
        )
        .select_from(Scan)
        .outerjoin(top_sq, top_sq.c.scan_id == Scan.id)
        .outerjoin(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions)
    ).one()

    total_farms = int(
        db.scalar(select(func.count(Farm.id)).where(Farm.user_id == current_user.id)) or 0
    )

    now_utc = datetime.now(timezone.utc)
    month_start = datetime(now_utc.year, now_utc.month, 1, tzinfo=timezone.utc)
    monthly_conditions = _scan_filter_conditions(current_user.id, month_start, None, farm_id)
    monthly_scan_count = int(
        db.scalar(select(func.count(Scan.id)).where(*monthly_conditions)) or 0
    )

    top_diseases = _fetch_disease_distribution(db, conditions, limit=1)
    recent_scans = [
        _to_recent_scan_item(scan)
        for scan in db.scalars(
            select(Scan)
            .options(
                joinedload(Scan.farm),
                selectinload(Scan.scan_results).joinedload(ScanResult.disease),
            )
            .where(*conditions)
            .order_by(Scan.created_at.desc())
            .limit(5)
        ).all()
    ]

    return AnalyticsDashboardData(
        total_scans=int(counts.total_scans or 0),
        healthy_scans=int(counts.healthy or 0),
        diseased_scans=int(counts.diseased or 0),
        uncertain_scans=int(counts.uncertain or 0),
        total_farms=total_farms,
        most_frequently_detected_disease=top_diseases[0] if top_diseases else None,
        monthly_scan_count=monthly_scan_count,
        recent_scans=recent_scans,
    )


def get_disease_statistics(
    db: Session,
    user_id: uuid.UUID | None,
    start_date: date | None = None,
    end_date: date | None = None,
    farm_id: uuid.UUID | None = None,
) -> DiseaseStatisticsData:
    """
    Compute confirmed disease detection statistics from saved ScanResult records.

    Uncertain/low-confidence predictions and Healthy classifications are excluded
    from confirmed disease detections.
    """
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    if user_id is not None:
        verify_owned_farm_if_provided(db, user_id, farm_id)
    conditions = _scan_filter_conditions(user_id, start_dt, end_dt, farm_id)

    top_sq = _top_result_subquery()
    valid_confident, _, is_diseased, _ = _classification_expressions(top_sq)

    total_valid_predictions = int(
        db.scalar(
            select(func.count(Scan.id))
            .select_from(Scan)
            .join(top_sq, top_sq.c.scan_id == Scan.id)
            .join(Disease, Disease.id == top_sq.c.disease_id)
            .where(*conditions, valid_confident)
        )
        or 0
    )

    disease_totals = _fetch_disease_distribution(db, conditions)
    utc_date_expr = cast(func.timezone("UTC", Scan.created_at), Date)
    date_rows = db.execute(
        select(
            Disease.id.label("disease_id"),
            utc_date_expr.label("det_date"),
            func.count(Scan.id).label("cnt"),
        )
        .select_from(Scan)
        .join(top_sq, top_sq.c.scan_id == Scan.id)
        .join(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions, is_diseased)
        .group_by(Disease.id, utc_date_expr)
        .order_by(utc_date_expr.asc())
    ).all()

    date_map: dict[uuid.UUID, list[DiseaseDateCountItem]] = {}
    for row in date_rows:
        date_map.setdefault(row.disease_id, []).append(
            DiseaseDateCountItem(detection_date=row.det_date, count=int(row.cnt))
        )

    disease_items = [
        DiseaseStatItem(
            disease_id=item.disease_id,
            disease_name=item.disease_name,
            slug=item.slug,
            total_detections=item.count,
            percentage_of_valid_predictions=safe_percentage(
                item.count, total_valid_predictions
            ),
            date_wise_counts=date_map.get(item.disease_id, []),
        )
        for item in disease_totals
    ]

    return DiseaseStatisticsData(
        total_valid_predictions=total_valid_predictions,
        most_detected_disease=disease_totals[0] if disease_totals else None,
        least_detected_disease=disease_totals[-1] if disease_totals else None,
        diseases=disease_items,
    )


def get_farm_analytics(
    db: Session,
    current_user: User,
    farm_id: uuid.UUID,
) -> FarmAnalyticsData:
    """Compute scan counts, disease distribution, and history for an owned farm."""
    farm = verify_owned_farm_if_provided(db, current_user.id, farm_id)
    assert farm is not None

    conditions = _scan_filter_conditions(current_user.id, None, None, farm.id)
    top_sq = _top_result_subquery()
    _, is_healthy, is_diseased, is_uncertain = _classification_expressions(top_sq)

    counts = db.execute(
        select(
            func.count(Scan.id).label("total_scans"),
            func.coalesce(func.sum(case((is_healthy, 1), else_=0)), 0).label("healthy"),
            func.coalesce(func.sum(case((is_diseased, 1), else_=0)), 0).label("diseased"),
            func.coalesce(func.sum(case((is_uncertain, 1), else_=0)), 0).label("uncertain"),
        )
        .select_from(Scan)
        .outerjoin(top_sq, top_sq.c.scan_id == Scan.id)
        .outerjoin(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions)
    ).one()

    distribution = _fetch_disease_distribution(db, conditions)
    scans = list(
        db.scalars(
            select(Scan)
            .options(
                joinedload(Scan.farm),
                selectinload(Scan.scan_results).joinedload(ScanResult.disease),
            )
            .where(*conditions)
            .order_by(Scan.created_at.desc())
            .limit(20)
        ).all()
    )
    history_items = [_to_recent_scan_item(scan) for scan in scans]

    return FarmAnalyticsData(
        farm=FarmAnalyticsFarmInfo(
            id=farm.id,
            farm_name=farm.farm_name,
            location=farm.location,
            district=farm.district,
            state=farm.state,
            area=farm.area,
            area_unit=farm.area_unit,
            soil_type=farm.soil_type,
        ),
        total_scans=int(counts.total_scans or 0),
        healthy_scans=int(counts.healthy or 0),
        diseased_scans=int(counts.diseased or 0),
        uncertain_scans=int(counts.uncertain or 0),
        disease_distribution=distribution,
        latest_scan=history_items[0] if history_items else None,
        scan_history=history_items,
    )


def get_monthly_analytics(
    db: Session,
    user_id: uuid.UUID | None,
    year: int | None = None,
    farm_id: uuid.UUID | None = None,
) -> list[MonthlyAnalyticsItem]:
    """Aggregate monthly scan counts and disease breakdowns in PostgreSQL."""
    if user_id is not None:
        verify_owned_farm_if_provided(db, user_id, farm_id)
    conditions = _scan_filter_conditions(user_id, None, None, farm_id)
    if year is not None:
        conditions.append(extract("year", func.timezone("UTC", Scan.created_at)) == year)

    top_sq = _top_result_subquery()
    _, is_healthy, is_diseased, is_uncertain = _classification_expressions(top_sq)
    month_expr = func.date_trunc("month", func.timezone("UTC", Scan.created_at))

    monthly_rows = db.execute(
        select(
            month_expr.label("month_dt"),
            func.count(Scan.id).label("total_scans"),
            func.coalesce(func.sum(case((is_healthy, 1), else_=0)), 0).label("healthy"),
            func.coalesce(func.sum(case((is_diseased, 1), else_=0)), 0).label("diseased"),
            func.coalesce(func.sum(case((is_uncertain, 1), else_=0)), 0).label("uncertain"),
        )
        .select_from(Scan)
        .outerjoin(top_sq, top_sq.c.scan_id == Scan.id)
        .outerjoin(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions)
        .group_by(month_expr)
        .order_by(month_expr.asc())
    ).all()

    disease_rows = db.execute(
        select(
            month_expr.label("month_dt"),
            Disease.name.label("disease_name"),
            func.count(Scan.id).label("cnt"),
        )
        .select_from(Scan)
        .join(top_sq, top_sq.c.scan_id == Scan.id)
        .join(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions, is_diseased)
        .group_by(month_expr, Disease.name)
        .order_by(month_expr.asc(), func.count(Scan.id).desc())
    ).all()

    disease_by_month: dict[str, list[MonthlyDiseaseCountItem]] = {}
    for row in disease_rows:
        month_key = row.month_dt.strftime("%Y-%m")
        disease_by_month.setdefault(month_key, []).append(
            MonthlyDiseaseCountItem(disease_name=row.disease_name, count=int(row.cnt))
        )

    results: list[MonthlyAnalyticsItem] = []
    for row in monthly_rows:
        month_key = row.month_dt.strftime("%Y-%m")
        results.append(
            MonthlyAnalyticsItem(
                month=month_key,
                total_scans=int(row.total_scans or 0),
                healthy_scans=int(row.healthy or 0),
                diseased_scans=int(row.diseased or 0),
                uncertain_scans=int(row.uncertain or 0),
                disease_wise_counts=disease_by_month.get(month_key, []),
            )
        )
    return results


def get_weekly_analytics(
    db: Session,
    current_user: User,
    start_date: date | None = None,
    end_date: date | None = None,
    farm_id: uuid.UUID | None = None,
) -> WeeklyAnalyticsData:
    """Aggregate weekly scan counts using UTC ISO weeks (Monday 00:00 UTC)."""
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    verify_owned_farm_if_provided(db, current_user.id, farm_id)
    conditions = _scan_filter_conditions(current_user.id, start_dt, end_dt, farm_id)

    top_sq = _top_result_subquery()
    _, is_healthy, is_diseased, is_uncertain = _classification_expressions(top_sq)
    week_expr = cast(func.date_trunc("week", func.timezone("UTC", Scan.created_at)), Date)

    rows = db.execute(
        select(
            week_expr.label("week_start"),
            func.count(Scan.id).label("total_scans"),
            func.coalesce(func.sum(case((is_healthy, 1), else_=0)), 0).label("healthy"),
            func.coalesce(func.sum(case((is_diseased, 1), else_=0)), 0).label("diseased"),
            func.coalesce(func.sum(case((is_uncertain, 1), else_=0)), 0).label("uncertain"),
        )
        .select_from(Scan)
        .outerjoin(top_sq, top_sq.c.scan_id == Scan.id)
        .outerjoin(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions)
        .group_by(week_expr)
        .order_by(week_expr.asc())
    ).all()

    return WeeklyAnalyticsData(
        week_definition=WEEK_DEFINITION,
        weeks=[
            WeeklyAnalyticsItem(
                week_start_date=row.week_start,
                total_scans=int(row.total_scans or 0),
                healthy_scans=int(row.healthy or 0),
                diseased_scans=int(row.diseased or 0),
                uncertain_scans=int(row.uncertain or 0),
            )
            for row in rows
        ],
    )


def get_health_distribution(
    db: Session,
    current_user: User,
    start_date: date | None = None,
    end_date: date | None = None,
    farm_id: uuid.UUID | None = None,
) -> HealthDistributionData:
    """Compute healthy vs diseased vs uncertain counts and percentages excluding failed scans."""
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    verify_owned_farm_if_provided(db, current_user.id, farm_id)
    conditions = _scan_filter_conditions(current_user.id, start_dt, end_dt, farm_id)

    top_sq = _top_result_subquery()
    _, is_healthy, is_diseased, is_uncertain = _classification_expressions(top_sq)

    row = db.execute(
        select(
            func.coalesce(func.sum(case((is_healthy, 1), else_=0)), 0).label("healthy"),
            func.coalesce(func.sum(case((is_diseased, 1), else_=0)), 0).label("diseased"),
            func.coalesce(func.sum(case((is_uncertain, 1), else_=0)), 0).label("uncertain"),
        )
        .select_from(Scan)
        .outerjoin(top_sq, top_sq.c.scan_id == Scan.id)
        .outerjoin(Disease, Disease.id == top_sq.c.disease_id)
        .where(*conditions)
    ).one()

    healthy = int(row.healthy or 0)
    diseased = int(row.diseased or 0)
    uncertain = int(row.uncertain or 0)
    total_classified = healthy + diseased + uncertain

    return HealthDistributionData(
        healthy_count=healthy,
        diseased_count=diseased,
        uncertain_count=uncertain,
        total_classified=total_classified,
        healthy_percentage=safe_percentage(healthy, total_classified),
        diseased_percentage=safe_percentage(diseased, total_classified),
        uncertain_percentage=safe_percentage(uncertain, total_classified),
        percentage_definition=(
            "Percentages are computed over completed scans excluding failed/invalid images "
            "(healthy_count + diseased_count + uncertain_count)."
        ),
    )


def get_confidence_analytics(
    db: Session,
    current_user: User,
    start_date: date | None = None,
    end_date: date | None = None,
    farm_id: uuid.UUID | None = None,
) -> ConfidenceAnalyticsData:
    """Compute AI confidence analytics strictly from real model predictions (`is_model_prediction=True`)."""
    start_dt, end_dt = validate_and_resolve_date_bounds(start_date, end_date)
    verify_owned_farm_if_provided(db, current_user.id, farm_id)
    conditions = _scan_filter_conditions(current_user.id, start_dt, end_dt, farm_id)
    threshold = settings.AI_CONFIDENCE_THRESHOLD

    row = db.execute(
        select(
            func.count(ScanResult.id).label("total"),
            func.avg(ScanResult.confidence_score).label("avg_conf"),
            func.min(ScanResult.confidence_score).label("min_conf"),
            func.max(ScanResult.confidence_score).label("max_conf"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            or_(
                                ScanResult.confidence_score < threshold,
                                ScanResult.prediction_status == "low_confidence",
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("low_count"),
            func.coalesce(
                func.sum(case((ScanResult.confidence_score < 0.4, 1), else_=0)), 0
            ).label("b1"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                ScanResult.confidence_score >= 0.4,
                                ScanResult.confidence_score < 0.6,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("b2"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                ScanResult.confidence_score >= 0.6,
                                ScanResult.confidence_score < 0.8,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("b3"),
            func.coalesce(
                func.sum(case((ScanResult.confidence_score >= 0.8, 1), else_=0)), 0
            ).label("b4"),
        )
        .select_from(ScanResult)
        .join(Scan, Scan.id == ScanResult.scan_id)
        .where(*conditions, ScanResult.is_model_prediction.is_(True))
    ).one()

    total = int(row.total or 0)
    return ConfidenceAnalyticsData(
        total_model_predictions=total,
        average_confidence=round(float(row.avg_conf), 4) if row.avg_conf is not None else None,
        min_confidence=round(float(row.min_conf), 4) if row.min_conf is not None else None,
        max_confidence=round(float(row.max_conf), 4) if row.max_conf is not None else None,
        low_confidence_count=int(row.low_count or 0),
        confidence_threshold=threshold,
        confidence_distribution=[
            ConfidenceBucketItem(range_label="0.00 - 0.39", count=int(row.b1 or 0)),
            ConfidenceBucketItem(range_label="0.40 - 0.59", count=int(row.b2 or 0)),
            ConfidenceBucketItem(range_label="0.60 - 0.79", count=int(row.b3 or 0)),
            ConfidenceBucketItem(range_label="0.80 - 1.00", count=int(row.b4 or 0)),
        ],
        disclaimer=(
            "Confidence scores reflect model probability on submitted images and do not "
            "constitute guaranteed agronomic or diagnostic certainty."
        ),
    )


def get_admin_platform_dashboard(db: Session) -> AdminPlatformDashboardData:
    """Aggregate platform-wide user, farm, scan, and disease statistics for admins."""
    total_users = int(db.scalar(select(func.count(User.id))) or 0)
    total_farms = int(db.scalar(select(func.count(Farm.id))) or 0)

    scan_counts = db.execute(
        select(
            func.count(Scan.id).label("total"),
            func.coalesce(func.sum(case((Scan.status == "completed", 1), else_=0)), 0).label(
                "completed"
            ),
            func.coalesce(func.sum(case((Scan.status == "failed", 1), else_=0)), 0).label(
                "failed"
            ),
        )
    ).one()

    disease_dist = _fetch_disease_distribution(db, conditions=[])
    monthly_trends = get_monthly_analytics(db=db, user_id=None)

    return AdminPlatformDashboardData(
        total_registered_users=total_users,
        total_farms=total_farms,
        total_scans=int(scan_counts.total or 0),
        total_completed_scans=int(scan_counts.completed or 0),
        total_failed_scans=int(scan_counts.failed or 0),
        disease_distribution=disease_dist,
        monthly_scan_trends=monthly_trends,
    )


def get_admin_users_analytics(db: Session) -> AdminUsersAnalyticsData:
    """Aggregate platform-wide user counts and per-user farm/scan totals for admins."""
    farm_counts_sq = (
        select(Farm.user_id, func.count(Farm.id).label("farm_cnt"))
        .group_by(Farm.user_id)
        .subquery()
    )
    scan_counts_sq = (
        select(Scan.user_id, func.count(Scan.id).label("scan_cnt"))
        .group_by(Scan.user_id)
        .subquery()
    )

    rows = db.execute(
        select(
            User.id,
            User.full_name,
            User.role,
            User.is_active,
            User.preferred_language,
            User.created_at,
            func.coalesce(farm_counts_sq.c.farm_cnt, 0).label("total_farms"),
            func.coalesce(scan_counts_sq.c.scan_cnt, 0).label("total_scans"),
        )
        .outerjoin(farm_counts_sq, farm_counts_sq.c.user_id == User.id)
        .outerjoin(scan_counts_sq, scan_counts_sq.c.user_id == User.id)
        .order_by(User.created_at.desc())
    ).all()

    users_list = [
        AdminUserSummaryItem(
            user_id=row.id,
            full_name=row.full_name,
            role=row.role,
            is_active=row.is_active,
            preferred_language=row.preferred_language,
            total_farms=int(row.total_farms or 0),
            total_scans=int(row.total_scans or 0),
            created_at=row.created_at,
        )
        for row in rows
    ]
    total_users = len(users_list)
    active_users = sum(1 for u in users_list if u.is_active)
    admin_users = sum(1 for u in users_list if u.role == "admin")
    farmer_users = sum(1 for u in users_list if u.role == "farmer")

    return AdminUsersAnalyticsData(
        total_users=total_users,
        active_users=active_users,
        admin_users=admin_users,
        farmer_users=farmer_users,
        users=users_list,
    )

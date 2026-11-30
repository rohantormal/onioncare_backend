"""Pydantic schemas for Phase 7 Analytics and Admin Analytics endpoints."""

from datetime import date, datetime
import uuid

from pydantic import BaseModel

from app.schemas.dashboard_schema import DashboardRecentScanItem


class AnalyticsDiseaseSummary(BaseModel):
    """Compact disease reference used in analytics responses."""

    disease_id: uuid.UUID
    disease_name: str
    slug: str
    count: int


class AnalyticsDashboardData(BaseModel):
    """Dashboard analytics payload for GET /api/v1/analytics/dashboard."""

    total_scans: int
    healthy_scans: int
    diseased_scans: int
    uncertain_scans: int
    total_farms: int
    most_frequently_detected_disease: AnalyticsDiseaseSummary | None = None
    monthly_scan_count: int
    recent_scans: list[DashboardRecentScanItem]


class AnalyticsDashboardApiResponse(BaseModel):
    """Standard API envelope wrapping AnalyticsDashboardData."""

    success: bool = True
    message: str = "Dashboard analytics retrieved successfully"
    data: AnalyticsDashboardData


class DiseaseDateCountItem(BaseModel):
    """Date-wise detection count for a disease."""

    detection_date: date
    count: int


class DiseaseStatItem(BaseModel):
    """Confirmed detection statistics for a single onion disease."""

    disease_id: uuid.UUID
    disease_name: str
    slug: str
    total_detections: int
    percentage_of_valid_predictions: float
    date_wise_counts: list[DiseaseDateCountItem]


class DiseaseStatisticsData(BaseModel):
    """Complete disease statistics payload for GET /api/v1/analytics/diseases."""

    total_valid_predictions: int
    most_detected_disease: AnalyticsDiseaseSummary | None = None
    least_detected_disease: AnalyticsDiseaseSummary | None = None
    diseases: list[DiseaseStatItem]


class DiseaseStatisticsApiResponse(BaseModel):
    """Standard API envelope wrapping DiseaseStatisticsData."""

    success: bool = True
    message: str = "Disease statistics retrieved successfully"
    data: DiseaseStatisticsData


class FarmAnalyticsFarmInfo(BaseModel):
    """Farm metadata included in farm-wise analytics."""

    id: uuid.UUID
    farm_name: str
    location: str | None = None
    district: str | None = None
    state: str | None = None
    area: float | None = None
    area_unit: str
    soil_type: str | None = None


class FarmAnalyticsData(BaseModel):
    """Farm-wise analytics payload for GET /api/v1/analytics/farms/{farm_id}."""

    farm: FarmAnalyticsFarmInfo
    total_scans: int
    healthy_scans: int
    diseased_scans: int
    uncertain_scans: int
    disease_distribution: list[AnalyticsDiseaseSummary]
    latest_scan: DashboardRecentScanItem | None = None
    scan_history: list[DashboardRecentScanItem]


class FarmAnalyticsApiResponse(BaseModel):
    """Standard API envelope wrapping FarmAnalyticsData."""

    success: bool = True
    message: str = "Farm analytics retrieved successfully"
    data: FarmAnalyticsData


class MonthlyDiseaseCountItem(BaseModel):
    """Disease count inside a monthly analytics bucket."""

    disease_name: str
    count: int


class MonthlyAnalyticsItem(BaseModel):
    """Monthly scan and classification statistics."""

    month: str
    total_scans: int
    healthy_scans: int
    diseased_scans: int
    uncertain_scans: int
    disease_wise_counts: list[MonthlyDiseaseCountItem]


class MonthlyAnalyticsApiResponse(BaseModel):
    """Standard API envelope wrapping monthly analytics list."""

    success: bool = True
    message: str = "Monthly analytics retrieved successfully"
    data: list[MonthlyAnalyticsItem]


class WeeklyAnalyticsItem(BaseModel):
    """Weekly scan and classification statistics."""

    week_start_date: date
    total_scans: int
    healthy_scans: int
    diseased_scans: int
    uncertain_scans: int


class WeeklyAnalyticsData(BaseModel):
    """Weekly analytics response with explicit week boundary documentation."""

    week_definition: str
    weeks: list[WeeklyAnalyticsItem]


class WeeklyAnalyticsApiResponse(BaseModel):
    """Standard API envelope wrapping WeeklyAnalyticsData."""

    success: bool = True
    message: str = "Weekly analytics retrieved successfully"
    data: WeeklyAnalyticsData


class HealthDistributionData(BaseModel):
    """Healthy vs diseased vs uncertain distribution for valid/completed scans."""

    healthy_count: int
    diseased_count: int
    uncertain_count: int
    total_classified: int
    healthy_percentage: float
    diseased_percentage: float
    uncertain_percentage: float
    percentage_definition: str


class HealthDistributionApiResponse(BaseModel):
    """Standard API envelope wrapping HealthDistributionData."""

    success: bool = True
    message: str = "Health distribution retrieved successfully"
    data: HealthDistributionData


class ConfidenceBucketItem(BaseModel):
    """Confidence score histogram bucket."""

    range_label: str
    count: int


class ConfidenceAnalyticsData(BaseModel):
    """AI confidence analytics derived strictly from actual model predictions."""

    total_model_predictions: int
    average_confidence: float | None = None
    min_confidence: float | None = None
    max_confidence: float | None = None
    low_confidence_count: int
    confidence_threshold: float
    confidence_distribution: list[ConfidenceBucketItem]
    disclaimer: str


class ConfidenceAnalyticsApiResponse(BaseModel):
    """Standard API envelope wrapping ConfidenceAnalyticsData."""

    success: bool = True
    message: str = "Confidence analytics retrieved successfully"
    data: ConfidenceAnalyticsData


class AdminPlatformDashboardData(BaseModel):
    """Aggregate platform analytics for admin dashboard."""

    total_registered_users: int
    total_farms: int
    total_scans: int
    total_completed_scans: int
    total_failed_scans: int
    disease_distribution: list[AnalyticsDiseaseSummary]
    monthly_scan_trends: list[MonthlyAnalyticsItem]


class AdminPlatformDashboardApiResponse(BaseModel):
    """Standard API envelope wrapping AdminPlatformDashboardData."""

    success: bool = True
    message: str = "Admin analytics dashboard retrieved successfully"
    data: AdminPlatformDashboardData


class AdminUserSummaryItem(BaseModel):
    """Per-user aggregate counts for admin user analytics."""

    user_id: uuid.UUID
    full_name: str
    role: str
    is_active: bool
    preferred_language: str
    total_farms: int
    total_scans: int
    created_at: datetime


class AdminUsersAnalyticsData(BaseModel):
    """Platform-wide user summary analytics."""

    total_users: int
    active_users: int
    admin_users: int
    farmer_users: int
    users: list[AdminUserSummaryItem]


class AdminUsersAnalyticsApiResponse(BaseModel):
    """Standard API envelope wrapping AdminUsersAnalyticsData."""

    success: bool = True
    message: str = "Admin user analytics retrieved successfully"
    data: AdminUsersAnalyticsData

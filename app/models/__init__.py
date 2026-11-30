"""Central registry importing all SQLAlchemy ORM models for Alembic discovery."""

from app.models.base import Base
from app.models.crop_tip import CropTip
from app.models.device_token import DeviceToken
from app.models.disease import Disease
from app.models.disease_treatment import DiseaseTreatment
from app.models.farm import Farm
from app.models.fertilizer import Fertilizer
from app.models.fertilizer_recommendation import FertilizerRecommendation
from app.models.notification import Notification
from app.models.notification_delivery_log import NotificationDeliveryLog
from app.models.notification_preference import NotificationPreference
from app.models.organic_treatment import OrganicTreatment
from app.models.password_reset_token import PasswordResetToken
from app.models.recommendation_history import RecommendationHistory
from app.models.refresh_token import RefreshToken
from app.models.reminder import Reminder
from app.models.report import Report
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.spray_recommendation import SprayRecommendation
from app.models.user import User

__all__ = [
    "Base",
    "User",
    "Farm",
    "Disease",
    "DiseaseTreatment",
    "OrganicTreatment",
    "Scan",
    "ScanResult",
    "SprayRecommendation",
    "Fertilizer",
    "FertilizerRecommendation",
    "CropTip",
    "Report",
    "Notification",
    "NotificationPreference",
    "DeviceToken",
    "Reminder",
    "NotificationDeliveryLog",
    "RefreshToken",
    "PasswordResetToken",
    "RecommendationHistory",
]

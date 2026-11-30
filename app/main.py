"""FastAPI application entry point for OnionCare AI Backend."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import check_database_connection
from app.middleware.security import SecurityAndObservabilityMiddleware
from app.routes.admin_analytics_routes import router as admin_analytics_router
from app.routes.admin_notification_routes import router as admin_notification_router
from app.routes.admin_recommendation_routes import router as admin_recommendation_router
from app.routes.analytics_routes import router as analytics_router
from app.routes.app_info_routes import router as app_info_router
from app.routes.auth_routes import router as auth_router
from app.routes.crop_tip_routes import router as crop_tip_router
from app.routes.dashboard_routes import router as dashboard_router
from app.routes.disease_routes import router as disease_router
from app.routes.farm_routes import router as farm_router
from app.routes.fertilizer_routes import router as fertilizer_router
from app.routes.history_routes import router as history_router
from app.routes.notification_routes import router as notification_router
from app.routes.organic_treatment_routes import router as organic_treatment_router
from app.routes.recommendation_routes import router as recommendation_router
from app.routes.reminder_routes import router as reminder_router
from app.routes.report_routes import router as report_router
from app.routes.scan_routes import router as scan_router
from app.routes.spray_routes import router as spray_router
from app.routes.treatment_routes import router as treatment_router
from app.routes.user_routes import router as user_router
from app.tasks.notification_scheduler import start_scheduler, stop_scheduler
from app.utils.exceptions import register_exception_handlers


settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("onioncare")


OPENAPI_TAGS = [
    {"name": "Health & App Info", "description": "Service health checks and application metadata."},
    {"name": "Authentication", "description": "User registration, login, JWT tokens, and password management."},
    {"name": "Dashboard", "description": "Farmer overview, scan statistics, recent scans, and alerts."},
    {"name": "Users", "description": "Farmer profile management and preferences."},
    {"name": "Farms", "description": "Farm CRUD operations for soil, land area, and location tracking."},
    {"name": "Scans & AI Detection", "description": "Onion leaf image upload, validation, and AI disease detection."},
    {"name": "Spray Recommendations", "description": "Verified agricultural spray and treatment recommendations."},
    {"name": "Disease Treatments", "description": "Cultural, sanitation, preventive, and verified chemical disease treatments."},
    {"name": "Organic Treatments", "description": "Organic and cultural onion management practices."},
    {"name": "Recommendations", "description": "Scan-based verified recommendations, context fertilizer advice, and history."},
    {"name": "Admin Recommendations", "description": "Admin-protected management of treatments, sprays, fertilizers, and crop tips."},
    {"name": "Diseases", "description": "Onion disease knowledge base, symptoms, causes, and prevention."},
    {"name": "Fertilizers", "description": "Stage-wise fertilizer guide and usage precautions."},
    {"name": "Crop Tips", "description": "Healthy onion cultivation practices and multilingual tips."},
    {"name": "Scan History", "description": "User-isolated scan history retrieval and management."},
    {"name": "Reports", "description": "Date-wise reports and downloadable PDF diagnostic and summary reports."},
    {"name": "Analytics", "description": "Farmer dashboard, disease, farm, weekly, monthly, and confidence analytics."},
    {"name": "Admin Analytics", "description": "Admin-protected platform-wide analytics."},
    {"name": "Languages", "description": "Supported languages (English, Marathi, Hindi) and user preference."},
    {"name": "Notifications", "description": "User notifications, device tokens, and alert preference settings."},
    {"name": "Reminders", "description": "Spray, irrigation, fertilizer, and crop-care reminder scheduling."},
    {"name": "Admin Notifications", "description": "Admin-protected notification dispatch and push delivery logs."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown lifecycle tasks."""
    logger.info(
        "Starting %s v%s (environment=%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )

    if settings.STORAGE_BACKEND == "local":
        settings.upload_dir_path.mkdir(parents=True, exist_ok=True)
        logger.info("Local upload directory ready at %s", settings.upload_dir_path)

    db_status = check_database_connection()
    if db_status["connected"]:
        logger.info("PostgreSQL database connection verified (%s)", db_status.get("database"))
    else:
        logger.warning("PostgreSQL database unavailable at startup; service starting in degraded mode")

    start_scheduler()

    yield

    stop_scheduler()
    logger.info("Shutting down %s", settings.APP_NAME)


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=f"{settings.APP_NAME} API",
        description=settings.APP_DESCRIPTION,
        version=settings.APP_VERSION,
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(SecurityAndObservabilityMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(app_info_router, prefix=settings.API_V1_PREFIX)
    application.include_router(auth_router, prefix=settings.API_V1_PREFIX)
    application.include_router(dashboard_router, prefix=settings.API_V1_PREFIX)
    application.include_router(user_router, prefix=settings.API_V1_PREFIX)
    application.include_router(farm_router, prefix=settings.API_V1_PREFIX)
    application.include_router(disease_router, prefix=settings.API_V1_PREFIX)
    application.include_router(fertilizer_router, prefix=settings.API_V1_PREFIX)
    application.include_router(crop_tip_router, prefix=settings.API_V1_PREFIX)
    application.include_router(treatment_router, prefix=settings.API_V1_PREFIX)
    application.include_router(organic_treatment_router, prefix=settings.API_V1_PREFIX)
    application.include_router(spray_router, prefix=settings.API_V1_PREFIX)
    application.include_router(recommendation_router, prefix=settings.API_V1_PREFIX)
    application.include_router(admin_recommendation_router, prefix=settings.API_V1_PREFIX)
    application.include_router(analytics_router, prefix=settings.API_V1_PREFIX)
    application.include_router(report_router, prefix=settings.API_V1_PREFIX)
    application.include_router(admin_analytics_router, prefix=settings.API_V1_PREFIX)
    application.include_router(notification_router, prefix=settings.API_V1_PREFIX)
    application.include_router(reminder_router, prefix=settings.API_V1_PREFIX)
    application.include_router(admin_notification_router, prefix=settings.API_V1_PREFIX)
    application.include_router(scan_router, prefix=settings.API_V1_PREFIX)
    application.include_router(history_router, prefix=settings.API_V1_PREFIX)

    @application.get(
        "/",
        tags=["Health & App Info"],
        summary="Root service status",
    )
    async def root() -> dict:
        """Return basic API metadata and documentation endpoints."""
        return {
            "success": True,
            "message": f"Welcome to {settings.APP_NAME} Backend API",
            "data": {
                "service": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "environment": settings.ENVIRONMENT,
                "docs_url": "/docs",
                "health_url": f"{settings.API_V1_PREFIX}/health",
            },
        }

    @application.get(
        f"{settings.API_V1_PREFIX}/health",
        tags=["Health & App Info"],
        summary="Service and database health check",
    )
    async def health_check() -> JSONResponse:
        """
        Verify that the FastAPI service and PostgreSQL database are healthy.

        Returns HTTP 200 when connected and HTTP 503 with a degraded status
        if PostgreSQL is unavailable, without exposing credentials.
        """
        db_health = check_database_connection()
        is_connected = bool(db_health.get("connected"))
        payload = {
            "success": is_connected,
            "message": (
                "Service is healthy"
                if is_connected
                else "Service degraded: database unavailable"
            ),
            "data": {
                "status": "ok" if is_connected else "degraded",
                "database": db_health.get("status", "disconnected"),
                "service": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "environment": settings.ENVIRONMENT,
                "storage_backend": settings.STORAGE_BACKEND,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        }
        return JSONResponse(
            status_code=(
                status.HTTP_200_OK
                if is_connected
                else status.HTTP_503_SERVICE_UNAVAILABLE
            ),
            content=payload,
        )

    return application


app = create_application()

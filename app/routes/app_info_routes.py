"""Public FastAPI route for non-sensitive Application Information."""

from fastapi import APIRouter, status
from pydantic import BaseModel

from app.config import get_settings


router = APIRouter(tags=["Health & App Info"])


SUPPORTED_LANGUAGES = ["English", "Marathi", "Hindi"]
SUPPORTED_DISEASE_CATEGORIES = [
    "Healthy",
    "Purple Blotch",
    "Downy Mildew",
    "Stemphylium Blight",
    "Botrytis Blight",
]


class AppInfoData(BaseModel):
    """Non-sensitive application metadata returned by GET /api/v1/app-info."""

    app_name: str
    api_version: str
    supported_languages: list[str]
    supported_disease_categories: list[str]
    supported_image_formats: list[str]
    max_upload_size_mb: int
    max_upload_size_bytes: int
    api_docs_path: str
    redoc_path: str


class AppInfoApiResponse(BaseModel):
    """Standard API envelope wrapping AppInfoData."""

    success: bool = True
    message: str = "Application information retrieved successfully"
    data: AppInfoData


@router.get(
    "/app-info",
    response_model=AppInfoApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get application capabilities and metadata",
)
def get_app_info() -> AppInfoApiResponse:
    """Return safe public metadata, supported languages, disease classes, and upload limits."""
    settings = get_settings()
    return AppInfoApiResponse(
        success=True,
        message="Application information retrieved successfully",
        data=AppInfoData(
            app_name=settings.APP_NAME,
            api_version=settings.APP_VERSION,
            supported_languages=SUPPORTED_LANGUAGES,
            supported_disease_categories=SUPPORTED_DISEASE_CATEGORIES,
            supported_image_formats=sorted(settings.allowed_image_extensions_set),
            max_upload_size_mb=settings.MAX_UPLOAD_SIZE_MB,
            max_upload_size_bytes=settings.max_upload_size_bytes,
            api_docs_path="/docs",
            redoc_path="/redoc",
        ),
    )

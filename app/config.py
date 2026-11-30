"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized configuration settings for the OnionCare AI Backend."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "OnionCare AI"
    APP_DESCRIPTION: str = (
        "AI-powered Onion Leaf Disease Detection & Spray Recommendation Backend API"
    )
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # PostgreSQL Database
    DATABASE_URL: str | None = None
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "onioncare_db"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = ""
    DB_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0, le=100)
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1, le=300)

    # JWT & Security
    JWT_SECRET_KEY: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=1)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1)
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1)

    # CORS
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    )

    # File Storage
    STORAGE_BACKEND: Literal["local", "s3", "cloudinary"] = "local"
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = Field(default=10, ge=1, le=50)
    ALLOWED_IMAGE_EXTENSIONS: list[str] = Field(
        default_factory=lambda: ["jpg", "jpeg", "png", "webp"]
    )

    # AWS S3 (Production)
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_REGION: str = "ap-south-1"
    AWS_S3_BUCKET_NAME: str | None = None

    # Cloudinary (Production)
    CLOUDINARY_CLOUD_NAME: str | None = None
    CLOUDINARY_API_KEY: str | None = None
    CLOUDINARY_API_SECRET: str | None = None

    # AI / ML Model & Gemini Vision
    AI_PROVIDER: Literal["gemini", "local_model"] = "gemini"
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_FALLBACK_MODELS: list[str] = Field(
        default_factory=lambda: ["gemini-3.5-flash", "gemini-3.1-flash-lite"]
    )
    MODEL_PATH: str = "app/ml_models/onion_disease_model/saved_model/onion_disease_model.pt"
    MODEL_VERSION: str = "v1.0.0"
    AI_CONFIDENCE_THRESHOLD: float = Field(default=0.60, ge=0.0, le=1.0)
    ENABLE_AI_MOCK_FALLBACK: bool = False
    MIN_IMAGE_DIMENSION: int = Field(default=64, ge=32)
    MAX_IMAGE_DIMENSION: int = Field(default=8000, ge=256)
    BLUR_VARIANCE_THRESHOLD: float = Field(default=25.0, ge=0.0)

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT: str = "100/minute"
    RATE_LIMIT_AUTH: str = "10/minute"

    # PDF Reporting
    PDF_FONT_PATH: str | None = None

    # Notifications, Reminders & Firebase Cloud Messaging
    FCM_ENABLED: bool = False
    FIREBASE_CREDENTIALS_PATH: str | None = None
    NOTIFICATION_DEFAULT_LANGUAGE: Literal["English", "Marathi", "Hindi"] = "English"
    NOTIFICATION_SCHEDULER_ENABLED: bool = False
    NOTIFICATION_TIMEZONE: str = "Asia/Kolkata"
    NOTIFICATION_MAX_RETRIES: int = Field(default=3, ge=1, le=10)

    # Logging
    LOG_LEVEL: str = "INFO"

    @field_validator("NOTIFICATION_DEFAULT_LANGUAGE", mode="before")
    @classmethod
    def normalize_notification_language(cls, value: str) -> str:
        """Accept either ISO codes ('en', 'mr', 'hi') or full language names."""
        if isinstance(value, str):
            mapping = {
                "en": "English",
                "english": "English",
                "mr": "Marathi",
                "marathi": "Marathi",
                "hi": "Hindi",
                "hindi": "Hindi",
            }
            return mapping.get(value.strip().lower(), value.strip())
        return value

    @field_validator("CORS_ORIGINS", "ALLOWED_IMAGE_EXTENSIONS", mode="before")
    @classmethod
    def parse_comma_separated_list(cls, value: str | list[str]) -> list[str]:
        """Allow either JSON arrays or comma-separated strings in environment variables."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @property
    def is_production(self) -> bool:
        """Return True when running in production environment."""
        return self.ENVIRONMENT == "production"

    @property
    def max_upload_size_bytes(self) -> int:
        """Return maximum allowed upload size in bytes."""
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def allowed_image_extensions_set(self) -> set[str]:
        """Return normalized lowercase set of allowed image extensions."""
        return {ext.lower().lstrip(".") for ext in self.ALLOWED_IMAGE_EXTENSIONS}

    @property
    def upload_dir_path(self) -> Path:
        """Return resolved Path to local upload directory."""
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path

    @property
    def effective_database_url(self) -> str:
        """
        Return the SQLAlchemy-compatible PostgreSQL connection URL.

        Supports Render-style `postgres://` URLs by normalizing to `postgresql+psycopg2://`,
        or constructs the URL from individual DB_* settings without hardcoding passwords.
        """
        if self.DATABASE_URL:
            url = self.DATABASE_URL.strip()
            if url.startswith("postgres://"):
                return url.replace("postgres://", "postgresql+psycopg2://", 1)
            if url.startswith("postgresql://"):
                return url.replace("postgresql://", "postgresql+psycopg2://", 1)
            return url

        if not self.DB_PASSWORD:
            raise ValueError(
                "Database credentials are not configured. Set DATABASE_URL or DB_PASSWORD in .env."
            )

        encoded_user = quote_plus(self.DB_USER)
        encoded_password = quote_plus(self.DB_PASSWORD)
        return (
            f"postgresql+psycopg2://{encoded_user}:{encoded_password}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance so .env is parsed once per process."""
    return Settings()

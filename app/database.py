"""PostgreSQL database engine, session management, and connectivity helpers."""

import logging
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.models.base import Base


logger = logging.getLogger("onioncare.database")
settings = get_settings()


def create_db_engine(database_url: str | None = None) -> Engine:
    """
    Create a configured SQLAlchemy 2.x Engine with connection pooling.

    Reads pooling parameters from application settings and enables
    `pool_pre_ping` to detect stale PostgreSQL connections automatically.
    """
    url = database_url or settings.effective_database_url
    return create_engine(
        url,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_pre_ping=True,
        future=True,
    )


engine: Engine = create_db_engine()

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that provides a scoped SQLAlchemy database session.

    Rolls back the transaction on unhandled errors and guarantees session
    cleanup after the request finishes.
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_connection(db_engine: Engine | None = None) -> dict[str, str | bool]:
    """
    Safely verify PostgreSQL connectivity by executing a lightweight `SELECT 1`.

    Never logs or returns raw connection strings, usernames, or passwords.
    """
    target_engine = db_engine or engine
    try:
        with target_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {
            "connected": True,
            "status": "connected",
            "database": settings.DB_NAME,
        }
    except SQLAlchemyError as exc:
        logger.warning("Database connectivity check failed: %s", exc.__class__.__name__)
        return {
            "connected": False,
            "status": "disconnected",
            "error": "PostgreSQL database is unavailable",
        }
    except Exception as exc:
        logger.warning("Unexpected error during database health check: %s", exc.__class__.__name__)
        return {
            "connected": False,
            "status": "disconnected",
            "error": "Database connectivity check failed",
        }


__all__ = [
    "Base",
    "engine",
    "SessionLocal",
    "create_db_engine",
    "get_db",
    "check_database_connection",
]

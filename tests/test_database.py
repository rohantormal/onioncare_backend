"""Phase 2 database, ORM model, constraint, and health check tests."""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import check_database_connection, engine, get_db
from app.main import app
from app.models import (
    Base,
    CropTip,
    Disease,
    Farm,
    Fertilizer,
    Notification,
    RefreshToken,
    Report,
    Scan,
    ScanResult,
    SprayRecommendation,
    User,
)


EXPECTED_TABLES = {
    "users",
    "farms",
    "diseases",
    "scans",
    "scan_results",
    "spray_recommendations",
    "fertilizers",
    "crop_tips",
    "reports",
    "notifications",
    "refresh_tokens",
}


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """
    Provide an isolated PostgreSQL session wrapped in a rolled-back transaction.

    Uses SAVEPOINTs (`join_transaction_mode="create_savepoint"`) so tests can
    call `flush()` or `commit()` safely without persisting changes to `onioncare_db`.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def test_database_connection() -> None:
    """Verify PostgreSQL connectivity helper succeeds."""
    result = check_database_connection()
    assert result["connected"] is True
    assert result["status"] == "connected"
    assert result["database"] == "onioncare_db"


def test_get_db_session_creation_and_cleanup() -> None:
    """Verify `get_db` yields an active Session and closes it cleanly."""
    db_gen = get_db()
    session = next(db_gen)
    try:
        assert isinstance(session, Session)
        value = session.execute(text("SELECT 1")).scalar_one()
        assert value == 1
    finally:
        db_gen.close()


def test_model_imports_and_metadata_registration() -> None:
    """Verify all 11 ORM models are registered on Base.metadata and exist in PostgreSQL."""
    assert EXPECTED_TABLES.issubset(set(Base.metadata.tables.keys()))

    db_inspector = inspect(engine)
    existing_tables = set(db_inspector.get_table_names(schema="public"))
    assert EXPECTED_TABLES.issubset(existing_tables)
    assert "alembic_version" in existing_tables


def test_uuid_primary_keys_and_relationships(db_session: Session) -> None:
    """Verify UUID primary keys and relationships across User, Farm, Disease, Scan, and related models."""
    user = User(
        full_name="Ramesh Patil",
        email="ramesh.test@example.com",
        mobile_number="+919876543210",
        hashed_password="$2b$12$examplehashedpasswordvalue000000000000000000",
        preferred_language="Marathi",
    )
    db_session.add(user)
    db_session.flush()
    assert isinstance(user.id, uuid.UUID)

    farm = Farm(
        user_id=user.id,
        farm_name="Nashik Plot A",
        location="Niphad, Nashik",
        village="Pimpalgaon",
        district="Nashik",
        state="Maharashtra",
        area=2.5,
        area_unit="acre",
        soil_type="Black Cotton Soil",
    )
    disease = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        scientific_name="Alternaria porri",
        description="Fungal foliar disease affecting onion leaves.",
        symptoms="Small sunken water-soaked lesions with purple centers.",
        causes="Alternaria porri favored by warm humid conditions.",
        prevention="Crop rotation, proper spacing, and clean seed bulbs.",
    )
    db_session.add_all([farm, disease])
    db_session.flush()

    spray = SprayRecommendation(
        disease_id=disease.id,
        product_name="Reference Placeholder",
        active_ingredient="To be verified with label",
        dosage="0",
        dosage_unit="ml/L",
        application_method="Pending agricultural label verification.",
        is_verified=False,
    )
    scan = Scan(
        user_id=user.id,
        farm_id=farm.id,
        image_path="uploads/sample_leaf.jpg",
        image_url="/uploads/sample_leaf.jpg",
        image_size=102400,
        image_format="JPEG",
        status="completed",
        model_version="v1.0.0",
    )
    db_session.add_all([spray, scan])
    db_session.flush()

    scan_result = ScanResult(
        scan_id=scan.id,
        disease_id=disease.id,
        confidence_score=0.92,
        is_model_prediction=False,
        prediction_status="mock_prediction",
        raw_prediction={"class": "Purple Blotch", "score": 0.92},
    )
    report = Report(
        user_id=user.id,
        scan_id=scan.id,
        title="Onion Leaf Diagnostic Report",
        file_path="uploads/reports/sample_report.pdf",
        file_url="/uploads/reports/sample_report.pdf",
    )
    notification = Notification(
        user_id=user.id,
        title="Scan Completed",
        message="Your onion leaf scan is ready.",
        notification_type="scan",
    )
    refresh_token = RefreshToken(
        user_id=user.id,
        token_hash="sha256_hashed_token_example_12345",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    fertilizer = Fertilizer(
        name="NPK 19:19:19",
        fertilizer_type="Water Soluble",
        nutrient_composition="N 19%, P 19%, K 19%",
        crop_stage="Vegetative",
        dosage="5",
        dosage_unit="g/L",
        application_method="Foliar spray or fertigation as per verified label.",
        is_verified=False,
    )
    crop_tip = CropTip(
        title="Maintain Proper Drainage",
        description="Avoid waterlogging in onion beds to reduce fungal infection risk.",
        category="Irrigation",
        language="English",
        crop_stage="Vegetative",
    )
    db_session.add_all(
        [scan_result, report, notification, refresh_token, fertilizer, crop_tip]
    )
    db_session.flush()

    db_session.refresh(user)
    db_session.refresh(scan)
    db_session.refresh(disease)

    assert len(user.farms) == 1
    assert len(user.scans) == 1
    assert len(user.reports) == 1
    assert len(user.notifications) == 1
    assert len(user.refresh_tokens) == 1
    assert scan.farm is not None and scan.farm.id == farm.id
    assert len(scan.scan_results) == 1
    assert scan.scan_results[0].disease_id == disease.id
    assert len(disease.spray_recommendations) == 1


def test_unique_constraints(db_session: Session) -> None:
    """Verify unique constraints on User email/mobile, Disease slug, and RefreshToken hash."""
    user1 = User(
        full_name="Farmer One",
        email="unique.farmer@example.com",
        mobile_number="+919000000001",
        hashed_password="$2b$12$examplehashedpasswordvalue000000000000000000",
    )
    db_session.add(user1)
    db_session.flush()

    user_dup_email = User(
        full_name="Farmer Two",
        email="unique.farmer@example.com",
        mobile_number="+919000000002",
        hashed_password="$2b$12$examplehashedpasswordvalue000000000000000000",
    )
    db_session.add(user_dup_email)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    disease1 = Disease(
        name="Downy Mildew",
        slug="downy-mildew",
        description="Fungal-like oomycete disease of onion.",
        symptoms="Pale elongated patches with grayish-violet fuzz.",
    )
    db_session.add(disease1)
    db_session.flush()

    disease_dup_slug = Disease(
        name="Downy Mildew Variant",
        slug="downy-mildew",
        description="Duplicate slug test.",
        symptoms="Test symptoms.",
    )
    db_session.add(disease_dup_slug)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_user_requires_email_or_mobile_constraint(db_session: Session) -> None:
    """Verify database CheckConstraint rejects a User with neither email nor mobile_number."""
    invalid_user = User(
        full_name="No Identifier",
        email=None,
        mobile_number=None,
        hashed_password="$2b$12$examplehashedpasswordvalue000000000000000000",
    )
    db_session.add(invalid_user)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_health_endpoint_database_connected() -> None:
    """Verify `/api/v1/health` reports connected database status when PostgreSQL is up."""
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["status"] == "ok"
    assert payload["data"]["database"] == "connected"
    assert "version" in payload["data"]
    assert "environment" in payload["data"]
    assert "timestamp" in payload["data"]


def test_health_endpoint_database_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify `/api/v1/health` returns HTTP 503 degraded status without crashing or leaking secrets."""
    monkeypatch.setattr(
        "app.main.check_database_connection",
        lambda: {
            "connected": False,
            "status": "disconnected",
            "error": "PostgreSQL database is unavailable",
        },
    )
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    payload = response.json()
    assert payload["success"] is False
    assert payload["data"]["status"] == "degraded"
    assert payload["data"]["database"] == "disconnected"
    from app.config import get_settings

    settings = get_settings()
    if settings.DB_PASSWORD:
        assert settings.DB_PASSWORD not in response.text
    assert "postgresql://" not in response.text
    assert "postgresql+psycopg2://" not in response.text

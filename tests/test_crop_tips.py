"""Phase 4 Pytest suite for Healthy Crop Tips APIs."""

from collections.abc import Generator
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.crop_tip import CropTip


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide an isolated PostgreSQL session rolled back after each test."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated database session."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_crop_tips_filtering_pagination_and_categories(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify crop tips filtering by language, category, crop stage, and pagination."""
    t1 = CropTip(
        title="Drip Irrigation Timing",
        description="Irrigate in early morning to minimize leaf wetness duration.",
        category="Irrigation",
        language="English",
        crop_stage="Vegetative",
        is_active=True,
    )
    t2 = CropTip(
        title="Soil Drainage Bed",
        description="Prepare raised beds in heavy black soils.",
        category="Soil Management",
        language="English",
        crop_stage="Transplanting",
        is_active=True,
    )
    t3 = CropTip(
        title="सिंचन व्यवस्थापन",
        description="सकाळच्या वेळी ठिबक सिंचन करा.",
        category="Irrigation",
        language="Marathi",
        crop_stage="Vegetative",
        is_active=True,
    )
    t4 = CropTip(
        title="Inactive Tip",
        description="Should not appear.",
        category="Irrigation",
        language="English",
        is_active=False,
    )
    db_session.add_all([t1, t2, t3, t4])
    db_session.flush()

    # Language filter
    marathi = client.get("/api/v1/crop-tips?language=Marathi")
    assert marathi.status_code == 200
    assert len(marathi.json()["data"]["items"]) == 1

    # Category + stage filter
    filtered = client.get(
        "/api/v1/crop-tips?language=English&category=Irrigation&crop_stage=Vegetative"
    )
    assert filtered.status_code == 200
    assert len(filtered.json()["data"]["items"]) == 1
    assert filtered.json()["data"]["items"][0]["title"] == "Drip Irrigation Timing"

    # Pagination
    paged = client.get("/api/v1/crop-tips?language=English&page=1&limit=1")
    assert paged.status_code == 200
    assert paged.json()["data"]["pagination"]["total"] == 2
    assert paged.json()["data"]["pagination"]["total_pages"] == 2
    assert len(paged.json()["data"]["items"]) == 1

    # Categories endpoint
    cats = client.get("/api/v1/crop-tips/categories?language=English")
    assert cats.status_code == 200
    assert cats.json()["data"] == ["Irrigation", "Soil Management"]

    # Details and 404
    assert client.get(f"/api/v1/crop-tips/{t1.id}").status_code == 200
    assert client.get(f"/api/v1/crop-tips/{t4.id}").status_code == 404
    assert client.get(f"/api/v1/crop-tips/{uuid.uuid4()}").status_code == 404

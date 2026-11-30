"""Phase 4 Pytest suite for Disease Library APIs."""

from collections.abc import Generator
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.disease import Disease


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


def test_list_diseases_empty_database(client: TestClient) -> None:
    """Verify disease listing returns an empty list cleanly when database has no records."""
    resp = client.get("/api/v1/diseases")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["items"] == []
    assert data["pagination"]["total"] == 0


def test_list_search_and_details_diseases(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify disease listing, search, details, and healthy classification flag."""
    healthy = Disease(
        name="Healthy",
        slug="healthy",
        description="Normal healthy onion leaves.",
        symptoms="No disease symptoms observed.",
        is_active=True,
    )
    purple = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        scientific_name="Alternaria porri",
        description="Common fungal leaf spot disease of onion.",
        symptoms="Small sunken white spots enlarging into purple lesions.",
        causes="Alternaria porri fungus in warm humid conditions.",
        prevention="Use disease-free seed, proper spacing, and crop rotation.",
        is_active=True,
    )
    inactive = Disease(
        name="Archived Entry",
        slug="archived-entry",
        description="Should not appear.",
        symptoms="None.",
        is_active=False,
    )
    db_session.add_all([healthy, purple, inactive])
    db_session.flush()

    list_resp = client.get("/api/v1/diseases?page=1&limit=10")
    assert list_resp.status_code == 200
    items = list_resp.json()["data"]["items"]
    assert len(items) == 2
    by_slug = {item["slug"]: item for item in items}
    assert by_slug["healthy"]["is_healthy"] is True
    assert by_slug["purple-blotch"]["is_healthy"] is False

    search_resp = client.get("/api/v1/diseases/search?q=purple")
    assert search_resp.status_code == 200
    search_items = search_resp.json()["data"]["items"]
    assert len(search_items) == 1
    assert search_items[0]["slug"] == "purple-blotch"

    detail_resp = client.get(f"/api/v1/diseases/{purple.id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["data"]["scientific_name"] == "Alternaria porri"


def test_disease_invalid_uuid_and_not_found(client: TestClient) -> None:
    """Verify invalid UUID returns HTTP 422 and missing UUID returns HTTP 404."""
    assert client.get("/api/v1/diseases/not-a-uuid").status_code == 422
    not_found = client.get(f"/api/v1/diseases/{uuid.uuid4()}")
    assert not_found.status_code == 404
    assert not_found.json()["error_code"] == "RESOURCE_NOT_FOUND"

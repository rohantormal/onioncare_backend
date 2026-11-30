"""Phase 4 Pytest suite for Farm Management CRUD and Farm Statistics."""

from collections.abc import Generator
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.disease import Disease
from app.models.scan import Scan
from app.models.scan_result import ScanResult


PASSWORD = "StrongPassword@123"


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


def _login_farmer(client: TestClient, email: str, mobile: str) -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Farm Owner",
            "email": email,
            "mobile_number": mobile,
            "password": PASSWORD,
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return login.json()["data"]


def test_farm_crud_lifecycle(client: TestClient) -> None:
    """Verify create, list, get by ID, update, and delete farm operations."""
    auth = _login_farmer(client, "farm1@example.com", "9810000001")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    create_resp = client.post(
        "/api/v1/farms",
        json={
            "farm_name": "My Onion Farm",
            "location": "Shrirampur",
            "village": "Belapur",
            "district": "Ahilyanagar",
            "state": "Maharashtra",
            "area": 2.5,
            "area_unit": "acre",
            "soil_type": "Black Soil",
        },
        headers=headers,
    )
    assert create_resp.status_code == 201
    farm = create_resp.json()["data"]
    farm_id = farm["id"]
    assert farm["farm_name"] == "My Onion Farm"
    assert farm["area"] == 2.5

    list_resp = client.get("/api/v1/farms", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["data"]["pagination"]["total"] == 1

    get_resp = client.get(f"/api/v1/farms/{farm_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["id"] == farm_id

    update_resp = client.put(
        f"/api/v1/farms/{farm_id}",
        json={"farm_name": "Updated Onion Farm", "area": 3.0, "area_unit": "guntha"},
        headers=headers,
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["data"]["farm_name"] == "Updated Onion Farm"
    assert update_resp.json()["data"]["area_unit"] == "guntha"

    del_resp = client.delete(f"/api/v1/farms/{farm_id}", headers=headers)
    assert del_resp.status_code == 200
    assert client.get(f"/api/v1/farms/{farm_id}", headers=headers).status_code == 404


def test_farm_validation_errors(client: TestClient) -> None:
    """Verify negative/zero area, invalid area_unit, and forbidden update fields are rejected."""
    auth = _login_farmer(client, "farmval@example.com", "9810000002")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    assert (
        client.post(
            "/api/v1/farms",
            json={"farm_name": "Bad Area", "area": -1.5, "area_unit": "acre"},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/farms",
            json={"farm_name": "Bad Unit", "area": 2.0, "area_unit": "bigha"},
            headers=headers,
        ).status_code
        == 422
    )

    farm_id = client.post(
        "/api/v1/farms",
        json={"farm_name": "Valid Farm", "area": 1.0, "area_unit": "hectare"},
        headers=headers,
    ).json()["data"]["id"]

    assert (
        client.put(
            f"/api/v1/farms/{farm_id}",
            json={"user_id": str(uuid.uuid4())},
            headers=headers,
        ).status_code
        == 422
    )


def test_farm_ownership_isolation(client: TestClient) -> None:
    """Verify a user cannot view, update, delete, or fetch stats for another user's farm."""
    owner_a = _login_farmer(client, "ownera@example.com", "9810000003")
    owner_b = _login_farmer(client, "ownerb@example.com", "9810000004")

    farm_id = client.post(
        "/api/v1/farms",
        json={"farm_name": "Owner A Farm", "area": 1.5, "area_unit": "acre"},
        headers={"Authorization": f"Bearer {owner_a['access_token']}"},
    ).json()["data"]["id"]

    headers_b = {"Authorization": f"Bearer {owner_b['access_token']}"}
    assert client.get(f"/api/v1/farms/{farm_id}", headers=headers_b).status_code == 404
    assert (
        client.put(
            f"/api/v1/farms/{farm_id}",
            json={"farm_name": "Hijacked"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/farms/{farm_id}", headers=headers_b).status_code == 404
    assert (
        client.get(f"/api/v1/farms/{farm_id}/statistics", headers=headers_b).status_code
        == 404
    )


def test_farm_pagination_and_search(client: TestClient) -> None:
    """Verify farm list supports search and pagination."""
    auth = _login_farmer(client, "farmpage@example.com", "9810000005")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    for name, loc in [
        ("Alpha Onion", "Nashik"),
        ("Beta Onion", "Pune"),
        ("Gamma Plot", "Nashik"),
    ]:
        assert (
            client.post(
                "/api/v1/farms",
                json={"farm_name": name, "location": loc, "area": 1.0, "area_unit": "acre"},
                headers=headers,
            ).status_code
            == 201
        )

    search_resp = client.get("/api/v1/farms?search=Nashik&page=1&limit=1", headers=headers)
    assert search_resp.status_code == 200
    data = search_resp.json()["data"]
    assert data["pagination"]["total"] == 2
    assert data["pagination"]["total_pages"] == 2
    assert len(data["items"]) == 1


def test_farm_delete_blocked_when_referenced_by_scans_and_statistics(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify historical scan preservation on delete and accurate farm statistics."""
    auth = _login_farmer(client, "farmstats@example.com", "9810000006")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    user_id = auth["user"]["id"]

    farm_id = client.post(
        "/api/v1/farms",
        json={"farm_name": "Stats Farm", "area": 4.0, "area_unit": "acre"},
        headers=headers,
    ).json()["data"]["id"]

    # Empty statistics first
    empty_stats = client.get(f"/api/v1/farms/{farm_id}/statistics", headers=headers)
    assert empty_stats.status_code == 200
    assert empty_stats.json()["data"]["total_scans"] == 0
    assert empty_stats.json()["data"]["disease_breakdown"] == []

    # Add scans + results
    healthy = Disease(
        name="Healthy",
        slug="healthy",
        description="Healthy onion foliage.",
        symptoms="No lesions.",
    )
    purple = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        description="Fungal foliar blotch.",
        symptoms="Purple spots.",
    )
    db_session.add_all([healthy, purple])
    db_session.flush()

    scan1 = Scan(
        user_id=user_id,
        farm_id=uuid.UUID(farm_id),
        image_path="uploads/s1.jpg",
        image_url="/uploads/s1.jpg",
        status="completed",
    )
    scan2 = Scan(
        user_id=user_id,
        farm_id=uuid.UUID(farm_id),
        image_path="uploads/s2.jpg",
        image_url="/uploads/s2.jpg",
        status="completed",
    )
    db_session.add_all([scan1, scan2])
    db_session.flush()
    db_session.add_all(
        [
            ScanResult(scan_id=scan1.id, disease_id=healthy.id, confidence_score=0.94),
            ScanResult(scan_id=scan2.id, disease_id=purple.id, confidence_score=0.87),
        ]
    )
    db_session.flush()

    stats_resp = client.get(f"/api/v1/farms/{farm_id}/statistics", headers=headers)
    assert stats_resp.status_code == 200
    stats = stats_resp.json()["data"]
    assert stats["total_scans"] == 2
    assert stats["healthy_scans"] == 1
    assert stats["disease_detected_scans"] == 1
    assert stats["latest_scan_date"] is not None
    assert len(stats["disease_breakdown"]) == 2

    # Deleting farm referenced by scans must fail cleanly without destroying scans
    del_resp = client.delete(f"/api/v1/farms/{farm_id}", headers=headers)
    assert del_resp.status_code == 400
    assert del_resp.json()["error_code"] == "FARM_HAS_SCANS"

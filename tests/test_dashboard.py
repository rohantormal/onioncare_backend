"""Phase 4 Pytest suite for Farmer Dashboard API."""

from collections.abc import Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.crop_tip import CropTip
from app.models.disease import Disease
from app.models.farm import Farm
from app.models.notification import Notification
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


def _register_and_login(
    client: TestClient,
    email: str,
    mobile: str,
    full_name: str,
    preferred_language: str = "Marathi",
) -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "mobile_number": mobile,
            "password": PASSWORD,
            "preferred_language": preferred_language,
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return login.json()["data"]


def test_dashboard_requires_authentication(client: TestClient) -> None:
    """Verify unauthenticated request to /api/v1/dashboard returns HTTP 401."""
    resp = client.get("/api/v1/dashboard")
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "UNAUTHORIZED"


def test_empty_dashboard(client: TestClient) -> None:
    """Verify dashboard returns zero counts and empty lists when farmer has no data."""
    auth = _register_and_login(client, "empty@example.com", "9800000001", "Empty Farmer")
    resp = client.get(
        "/api/v1/dashboard",
        headers={"Authorization": f"Bearer {auth['access_token']}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    data = body["data"]
    assert data["farmer"]["full_name"] == "Empty Farmer"
    assert data["farmer"]["preferred_language"] == "Marathi"
    assert data["statistics"] == {
        "total_farms": 0,
        "total_scans": 0,
        "healthy_scans": 0,
        "disease_detected": 0,
    }
    assert data["recent_scans"] == []
    assert data["recent_notifications"] == []
    assert data["crop_tips"] == []


def test_authenticated_dashboard_and_isolation(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify dashboard returns accurate PostgreSQL stats and isolates other users' data."""
    farmer_a = _register_and_login(
        client, "dash.a@example.com", "9800000011", "Farmer A", "Marathi"
    )
    farmer_b = _register_and_login(
        client, "dash.b@example.com", "9800000012", "Farmer B", "English"
    )
    farmer_a_id = farmer_a["user"]["id"]
    farmer_b_id = farmer_b["user"]["id"]

    # Seed diseases
    healthy = Disease(
        name="Healthy",
        slug="healthy",
        description="Healthy onion crop leaf.",
        symptoms="Uniform green foliage without lesions.",
    )
    purple = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        scientific_name="Alternaria porri",
        description="Fungal disease causing purple lesions.",
        symptoms="Water-soaked lesions turning purplish.",
    )
    db_session.add_all([healthy, purple])
    db_session.flush()

    # Seed farms, scans, notifications for Farmer A and Farmer B
    farm_a = Farm(user_id=farmer_a_id, farm_name="Nashik Plot", area=2.0, area_unit="acre")
    farm_b = Farm(user_id=farmer_b_id, farm_name="Pune Plot", area=3.0, area_unit="acre")
    db_session.add_all([farm_a, farm_b])
    db_session.flush()

    scan_a1 = Scan(
        user_id=farmer_a_id,
        farm_id=farm_a.id,
        image_path="uploads/a1.jpg",
        image_url="/uploads/a1.jpg",
        status="completed",
    )
    scan_a2 = Scan(
        user_id=farmer_a_id,
        farm_id=farm_a.id,
        image_path="uploads/a2.jpg",
        image_url="/uploads/a2.jpg",
        status="completed",
    )
    scan_b1 = Scan(
        user_id=farmer_b_id,
        farm_id=farm_b.id,
        image_path="uploads/b1.jpg",
        image_url="/uploads/b1.jpg",
        status="completed",
    )
    db_session.add_all([scan_a1, scan_a2, scan_b1])
    db_session.flush()

    db_session.add_all(
        [
            ScanResult(scan_id=scan_a1.id, disease_id=healthy.id, confidence_score=0.95),
            ScanResult(scan_id=scan_a2.id, disease_id=purple.id, confidence_score=0.88),
            ScanResult(scan_id=scan_b1.id, disease_id=purple.id, confidence_score=0.91),
            Notification(user_id=farmer_a_id, title="Alert A", message="Scan A2 ready"),
            Notification(user_id=farmer_b_id, title="Alert B", message="Secret B alert"),
            CropTip(
                title="पाण्याचा निचरा",
                description="कांदा पिकात पाणी साचू देऊ नका.",
                category="Irrigation",
                language="Marathi",
            ),
            CropTip(
                title="English Tip",
                description="Avoid over-irrigation.",
                category="Irrigation",
                language="English",
            ),
        ]
    )
    db_session.flush()

    resp = client.get(
        "/api/v1/dashboard",
        headers={"Authorization": f"Bearer {farmer_a['access_token']}"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["statistics"] == {
        "total_farms": 1,
        "total_scans": 2,
        "healthy_scans": 1,
        "disease_detected": 1,
    }
    assert len(data["recent_scans"]) == 2
    assert len(data["recent_notifications"]) == 1
    assert data["recent_notifications"][0]["title"] == "Alert A"
    assert len(data["crop_tips"]) == 1
    assert data["crop_tips"][0]["language"] == "Marathi"

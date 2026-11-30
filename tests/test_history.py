"""Phase 5 Pytest suite for user-isolated Scan History retrieval, filtering, and deletion."""

from collections.abc import Generator
from io import BytesIO
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pytest
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import engine, get_db
from app.main import app
from app.models.disease import Disease
from app.models.farm import Farm
from app.models.scan import Scan
from app.models.user import User
from app.services.gemini_vision_service import GeminiVisionResult
from app.utils.file_storage import resolve_local_scan_image_path
from app.utils.security import hash_password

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
def client(
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Provide a TestClient wired to an isolated DB session and temporary upload directory."""
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _create_user_and_login(client: TestClient, db_session: Session, email: str, mobile: str) -> dict:
    user = User(
        full_name="History Farmer",
        email=email,
        mobile_number=mobile,
        hashed_password=hash_password(PASSWORD),
        preferred_language="English",
        role="farmer",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    res = client.post("/api/v1/auth/login", json={"identifier": email, "password": PASSWORD})
    assert res.status_code == 200
    return res.json()["data"]


def _make_leaf_bytes() -> bytes:
    img = Image.new("RGB", (200, 200), color=(40, 110, 40))
    draw = ImageDraw.Draw(img)
    draw.line((20, 20, 180, 180), fill=(180, 230, 100), width=4)
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_history_list_filters_isolation_and_delete_cleanup(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify paginated history listing, filters, user isolation, and local file cleanup on delete."""
    auth_a = _create_user_and_login(client, db_session, "hist_a@example.com", "+919000000201")
    auth_b = _create_user_and_login(client, db_session, "hist_b@example.com", "+919000000202")
    headers_a = {"Authorization": f"Bearer {auth_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {auth_b['access_token']}"}

    farm_a = Farm(user_id=uuid.UUID(auth_a["user"]["id"]), farm_name="Lasalgaon Farm")
    healthy = Disease(
        name="Healthy",
        slug="healthy",
        scientific_name="Allium cepa",
        description="Healthy onion crop",
        symptoms="None",
        causes="None",
        prevention="Maintain hygiene",
        is_active=True,
    )
    db_session.add_all([farm_a, healthy])
    db_session.flush()

    monkeypatch.setattr(
        "app.services.ai_service.analyze_onion_leaf_with_gemini",
        lambda image_bytes, mime_type="image/jpeg": GeminiVisionResult(
            is_onion_leaf=True,
            predicted_class="Healthy",
            confidence_score=0.95,
            observed_symptoms="Green tubular leaves without spots.",
            reasoning="Healthy foliage.",
            model_used="gemini-3.8-flash",
        ),
    )

    # User A uploads & analyzes Scan 1 (with farm_id), and uploads Scan 2 (without farm_id or analysis)
    up1 = client.post(
        "/api/v1/scans/upload",
        headers=headers_a,
        data={"farm_id": str(farm_a.id)},
        files={"file": ("leaf1.jpg", _make_leaf_bytes(), "image/jpeg")},
    )
    scan1_id = up1.json()["data"]["scan_id"]
    assert client.post(f"/api/v1/scans/{scan1_id}/analyze", headers=headers_a).status_code == 200

    up2 = client.post(
        "/api/v1/scans/upload",
        headers=headers_a,
        files={"file": ("leaf2.jpg", _make_leaf_bytes(), "image/jpeg")},
    )
    scan2_id = up2.json()["data"]["scan_id"]

    # List all history for User A
    r_list = client.get("/api/v1/history", headers=headers_a)
    assert r_list.status_code == 200
    data = r_list.json()["data"]
    assert data["pagination"]["total"] == 2

    # Filter by farm_id and disease_id returns only Scan 1
    r_filtered = client.get(
        f"/api/v1/history?farm_id={farm_a.id}&disease_id={healthy.id}",
        headers=headers_a,
    )
    assert r_filtered.status_code == 200
    items_f = r_filtered.json()["data"]["items"]
    assert len(items_f) == 1
    assert items_f[0]["scan_id"] == scan1_id
    assert items_f[0]["farm_name"] == "Lasalgaon Farm"
    assert items_f[0]["disease_name"] == "Healthy"

    # Filter by status=uploaded returns Scan 2
    r_uploaded = client.get("/api/v1/history?status=uploaded", headers=headers_a)
    assert r_uploaded.json()["data"]["pagination"]["total"] == 1
    assert r_uploaded.json()["data"]["items"][0]["scan_id"] == scan2_id

    # User B sees empty history and cannot access or delete User A's scans
    assert client.get("/api/v1/history", headers=headers_b).json()["data"]["pagination"]["total"] == 0
    assert client.get(f"/api/v1/history/{scan1_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/history/{scan1_id}", headers=headers_b).status_code == 404

    # Detail endpoint works for User A
    r_detail = client.get(f"/api/v1/history/{scan1_id}", headers=headers_a)
    assert r_detail.status_code == 200
    assert r_detail.json()["data"]["confidence_score"] == 0.95

    # Deleting Scan 1 removes DB record and physical stored image
    scan1_row = db_session.get(Scan, uuid.UUID(scan1_id))
    stored_path = resolve_local_scan_image_path(scan1_row.image_path)
    assert stored_path.exists()

    r_del = client.delete(f"/api/v1/history/{scan1_id}", headers=headers_a)
    assert r_del.status_code == 200
    assert not stored_path.exists()
    assert client.get(f"/api/v1/history/{scan1_id}", headers=headers_a).status_code == 404

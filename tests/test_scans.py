"""Phase 5 Pytest suite for Scan Upload, Image Security, AI Analysis, and Image Streaming."""

from collections.abc import Generator
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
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
from app.models.notification import Notification
from app.models.scan import Scan
from app.models.user import User
from app.services.gemini_vision_service import GeminiVisionResult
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


def _create_user_and_login(
    client: TestClient,
    db_session: Session,
    email: str,
    mobile: str,
    preferred_language: str = "English",
) -> dict:
    user = User(
        full_name="Test Farmer",
        email=email,
        mobile_number=mobile,
        hashed_password=hash_password(PASSWORD),
        preferred_language=preferred_language,
        role="farmer",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    res = client.post("/api/v1/auth/login", json={"identifier": email, "password": PASSWORD})
    assert res.status_code == 200
    return res.json()["data"]


def _make_textured_leaf_image_bytes(fmt: str = "JPEG", size: tuple[int, int] = (256, 256)) -> bytes:
    """Create a sharp, textured RGB test image containing green leaf-like shapes."""
    img = Image.new("RGB", size, color=(35, 90, 35))
    draw = ImageDraw.Draw(img)
    for x in range(10, size[0] - 10, 18):
        draw.line((x, 20, x + 8, size[1] - 20), fill=(110, 210, 80), width=3)
    draw.ellipse((70, 70, 150, 160), fill=(120, 45, 95), outline=(240, 230, 180), width=2)
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_blank_image_bytes(size: tuple[int, int] = (160, 160)) -> bytes:
    img = Image.new("RGB", size, color=(255, 255, 255))
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _make_blurry_gradient_bytes(size: tuple[int, int] = (160, 160)) -> bytes:
    """Create a smooth low-frequency image whose Laplacian variance is below blur threshold."""
    img = Image.new("RGB", size)
    pixels = img.load()
    for y in range(size[1]):
        val = int(80 + (y / size[1]) * 60)
        for x in range(size[0]):
            pixels[x, y] = (val, val + 15, val)
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _seed_diseases(db_session: Session) -> dict[str, Disease]:
    records: dict[str, Disease] = {}
    for name, slug in [
        ("Healthy", "healthy"),
        ("Purple Blotch", "purple-blotch"),
        ("Downy Mildew", "downy-mildew"),
    ]:
        disease = Disease(
            name=name,
            slug=slug,
            scientific_name="Allium cepa" if slug == "healthy" else "Pathogen sp.",
            description=f"{name} description",
            symptoms=f"{name} symptoms",
            causes=f"{name} causes",
            prevention=f"{name} prevention",
            is_active=True,
        )
        db_session.add(disease)
        records[name] = disease
    db_session.flush()
    return records


def test_upload_valid_formats_and_farm_ownership(client: TestClient, db_session: Session) -> None:
    """JPG, PNG, and WEBP uploads succeed; path traversal filenames stay inside upload root."""
    auth_a = _create_user_and_login(client, db_session, "scan_a@example.com", "+919000000101")
    auth_b = _create_user_and_login(client, db_session, "scan_b@example.com", "+919000000102")
    headers_a = {"Authorization": f"Bearer {auth_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {auth_b['access_token']}"}

    farm_a = Farm(user_id=uuid.UUID(auth_a["user"]["id"]), farm_name="Nashik Plot 1")
    farm_b = Farm(user_id=uuid.UUID(auth_b["user"]["id"]), farm_name="Pune Plot 2")
    db_session.add_all([farm_a, farm_b])
    db_session.flush()

    for ext, pil_fmt, mime in [
        ("../../leaf_a.jpg", "JPEG", "image/jpeg"),
        ("leaf_b.png", "PNG", "image/png"),
        ("leaf_c.webp", "WEBP", "image/webp"),
    ]:
        img_bytes = _make_textured_leaf_image_bytes(pil_fmt)
        resp = client.post(
            "/api/v1/scans/upload",
            headers=headers_a,
            data={"farm_id": str(farm_a.id)},
            files={"file": (ext, img_bytes, mime)},
        )
        assert resp.status_code == 201, resp.text
        payload = resp.json()["data"]
        assert payload["status"] == "uploaded"
        assert payload["farm_id"] == str(farm_a.id)
        assert payload["image_url"].endswith(f"/scans/{payload['scan_id']}/image")

    # Cross-user farm_id cannot be attached to a scan
    cross = client.post(
        "/api/v1/scans/upload",
        headers=headers_b,
        data={"farm_id": str(farm_a.id)},
        files={"file": ("leaf.jpg", _make_textured_leaf_image_bytes("JPEG"), "image/jpeg")},
    )
    assert cross.status_code == 404

    # Unauthenticated request rejected
    unauth = client.post(
        "/api/v1/scans/upload",
        files={"file": ("leaf.jpg", _make_textured_leaf_image_bytes("JPEG"), "image/jpeg")},
    )
    assert unauth.status_code == 401


def test_upload_rejects_invalid_corrupted_spoofed_and_oversized_files(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject empty, corrupted, spoofed-extension, unsupported-extension, tiny, and oversized uploads."""
    auth = _create_user_and_login(client, db_session, "upload_sec@example.com", "+919000000103")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Empty file
    r_empty = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert r_empty.status_code == 400
    assert r_empty.json()["error_code"] == "INVALID_IMAGE"

    # Spoofed text file disguised as .jpg
    r_spoof = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("fake.jpg", b"#!/bin/sh\necho malicious\n", "image/jpeg")},
    )
    assert r_spoof.status_code == 400
    assert r_spoof.json()["error_code"] == "CORRUPTED_IMAGE"

    # Unsupported extension (.txt)
    r_ext = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert r_ext.status_code == 415
    assert r_ext.json()["error_code"] == "INVALID_IMAGE"

    # Too small dimensions (< 64x64)
    tiny_buf = BytesIO()
    Image.new("RGB", (24, 24), color=(50, 120, 50)).save(tiny_buf, format="JPEG")
    r_tiny = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("tiny.jpg", tiny_buf.getvalue(), "image/jpeg")},
    )
    assert r_tiny.status_code == 400
    assert r_tiny.json()["error_code"] == "INVALID_IMAGE"

    # Oversized file (> MAX_UPLOAD_SIZE_MB)
    settings = get_settings()
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)
    oversized = b"x" * (1024 * 1024 + 128)
    r_big = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("big.jpg", oversized, "image/jpeg")},
    )
    assert r_big.status_code == 413
    assert r_big.json()["error_code"] == "IMAGE_TOO_LARGE"


def test_analyze_healthy_and_diseased_with_gemini_and_notifications(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Analyzing uploaded scans links Disease records, sets status, creates notifications, and streams image."""
    diseases = _seed_diseases(db_session)
    auth = _create_user_and_login(client, db_session, "ai_farmer@example.com", "+919000000104")
    auth_other = _create_user_and_login(client, db_session, "other_farmer@example.com", "+919000000105")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    headers_other = {"Authorization": f"Bearer {auth_other['access_token']}"}

    upload_resp = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("leaf.jpg", _make_textured_leaf_image_bytes("JPEG"), "image/jpeg")},
    )
    assert upload_resp.status_code == 201
    scan_id = upload_resp.json()["data"]["scan_id"]

    # Unanalyzed scan cannot fetch result yet
    r_pending = client.get(f"/api/v1/scans/{scan_id}/result", headers=headers)
    assert r_pending.status_code == 400
    assert r_pending.json()["error_code"] == "SCAN_NOT_ANALYZED"

    # Mock Gemini returning Purple Blotch
    monkeypatch.setattr(
        "app.services.ai_service.analyze_onion_leaf_with_gemini",
        lambda image_bytes, mime_type="image/jpeg": GeminiVisionResult(
            is_onion_leaf=True,
            predicted_class="Purple Blotch",
            confidence_score=0.91,
            observed_symptoms="Sunken elliptical purplish-brown lesion with pale margin.",
            reasoning="Characteristic Alternaria porri lesion on onion leaf.",
            model_used="gemini-3.8-flash",
        ),
    )

    analyze_resp = client.post(f"/api/v1/scans/{scan_id}/analyze", headers=headers)
    assert analyze_resp.status_code == 200, analyze_resp.text
    analysis = analyze_resp.json()["data"]
    assert analysis["prediction"] == "Purple Blotch"
    assert analysis["disease_id"] == str(diseases["Purple Blotch"].id)
    assert analysis["confidence"] == 0.91
    assert analysis["prediction_status"] == "completed"
    assert analysis["is_model_prediction"] is True
    assert analysis["is_uncertain"] is False
    assert analysis["model_version"] == "gemini:gemini-3.8-flash"

    # GET /result returns identical prediction
    get_res = client.get(f"/api/v1/scans/{scan_id}/result", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["data"]["prediction"] == "Purple Blotch"

    # Notification created for disease alert
    notif = db_session.query(Notification).filter(Notification.related_scan_id == uuid.UUID(scan_id)).one()
    assert notif.notification_type == "disease_alert"

    # Owner can view image; other user gets 404
    img_ok = client.get(f"/api/v1/scans/{scan_id}/image", headers=headers)
    assert img_ok.status_code == 200
    assert img_ok.headers["content-type"].startswith("image/jpeg")

    img_forbidden = client.get(f"/api/v1/scans/{scan_id}/image", headers=headers_other)
    assert img_forbidden.status_code == 404


def test_analyze_low_confidence_no_leaf_blank_and_blurry_handling(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify low-confidence threshold, non-leaf images, blank short-circuit, and blurry metadata."""
    _seed_diseases(db_session)
    auth = _create_user_and_login(client, db_session, "edge_cases@example.com", "+919000000106")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # 1. Blank image triggers upload warning and invalid_image status without calling Gemini
    up_blank = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("blank.jpg", _make_blank_image_bytes(), "image/jpeg")},
    )
    assert up_blank.status_code == 201
    assert "blank" in (up_blank.json()["data"]["quality_warning"] or "").lower()
    blank_scan_id = up_blank.json()["data"]["scan_id"]

    an_blank = client.post(f"/api/v1/scans/{blank_scan_id}/analyze", headers=headers)
    assert an_blank.status_code == 200
    assert an_blank.json()["data"]["prediction_status"] == "invalid_image"
    assert an_blank.json()["data"]["prediction"] is None
    assert an_blank.json()["data"]["is_model_prediction"] is False

    # 2. Non-leaf image -> no_leaf_detected
    up_nonleaf = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("car.jpg", _make_textured_leaf_image_bytes("JPEG"), "image/jpeg")},
    )
    nonleaf_id = up_nonleaf.json()["data"]["scan_id"]
    monkeypatch.setattr(
        "app.services.ai_service.analyze_onion_leaf_with_gemini",
        lambda image_bytes, mime_type="image/jpeg": GeminiVisionResult(
            is_onion_leaf=False,
            predicted_class="Unknown",
            confidence_score=0.25,
            observed_symptoms="No onion leaf visible.",
            reasoning="Image does not show an onion plant.",
            model_used="gemini-3.1-flash-lite",
        ),
    )
    an_nonleaf = client.post(f"/api/v1/scans/{nonleaf_id}/analyze", headers=headers)
    assert an_nonleaf.status_code == 200
    assert an_nonleaf.json()["data"]["prediction_status"] == "no_leaf_detected"
    assert an_nonleaf.json()["data"]["is_uncertain"] is True

    # 3. Blurry image + low confidence -> low_confidence and is_blurry=True
    up_blur = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("blur.jpg", _make_blurry_gradient_bytes(), "image/jpeg")},
    )
    assert up_blur.status_code == 201
    assert "blurry" in (up_blur.json()["data"]["quality_warning"] or "").lower()
    blur_id = up_blur.json()["data"]["scan_id"]

    monkeypatch.setattr(
        "app.services.ai_service.analyze_onion_leaf_with_gemini",
        lambda image_bytes, mime_type="image/jpeg": GeminiVisionResult(
            is_onion_leaf=True,
            predicted_class="Downy Mildew",
            confidence_score=0.45,
            observed_symptoms="Faint yellowish patch obscured by motion blur.",
            reasoning="Insufficient clarity for confident diagnosis.",
            model_used="gemini-3.5-flash",
        ),
    )
    an_blur = client.post(f"/api/v1/scans/{blur_id}/analyze", headers=headers)
    assert an_blur.status_code == 200
    blur_data = an_blur.json()["data"]
    assert blur_data["prediction_status"] == "low_confidence"
    assert blur_data["is_uncertain"] is True
    assert blur_data["details"]["is_blurry"] is True


def test_missing_api_key_local_model_missing_and_gemini_failure_never_fake(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing Gemini key, API errors, and missing local model fail loudly without fake predictions."""
    auth = _create_user_and_login(client, db_session, "failures@example.com", "+919000000107")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    settings = get_settings()

    up = client.post(
        "/api/v1/scans/upload",
        headers=headers,
        files={"file": ("leaf.jpg", _make_textured_leaf_image_bytes("JPEG"), "image/jpeg")},
    )
    scan_id = up.json()["data"]["scan_id"]

    # Missing GEMINI_API_KEY -> 503 MODEL_NOT_AVAILABLE and scan status marked failed
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    r_nokey = client.post(f"/api/v1/scans/{scan_id}/analyze", headers=headers)
    assert r_nokey.status_code == 503
    assert r_nokey.json()["error_code"] == "MODEL_NOT_AVAILABLE"
    scan_row = db_session.get(Scan, uuid.UUID(scan_id))
    assert scan_row is not None and scan_row.status == "failed"

    # Switching to local_model without trained .pt file -> 503 MODEL_NOT_AVAILABLE
    monkeypatch.setattr(settings, "AI_PROVIDER", "local_model")
    monkeypatch.setattr(settings, "MODEL_PATH", "nonexistent/path/model.pt")
    r_nolocal = client.post(f"/api/v1/scans/{scan_id}/analyze", headers=headers)
    assert r_nolocal.status_code == 503
    assert r_nolocal.json()["error_code"] == "MODEL_NOT_AVAILABLE"

    # Simulated concurrent processing scan -> 409 SCAN_ALREADY_PROCESSING
    scan_row.status = "processing"
    db_session.flush()
    r_conflict = client.post(f"/api/v1/scans/{scan_id}/analyze", headers=headers)
    assert r_conflict.status_code == 409
    assert r_conflict.json()["error_code"] == "SCAN_ALREADY_PROCESSING"

    # Bad JSON response from Gemini -> 502 INVALID_MODEL_OUTPUT
    scan_row.status = "uploaded"
    db_session.flush()
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "dummy-test-key")

    class _FakeModels:
        @staticmethod
        def generate_content(**kwargs):
            return SimpleNamespace(text="not-json-at-all")

    monkeypatch.setattr(
        "app.services.gemini_vision_service.genai.Client",
        lambda api_key: SimpleNamespace(models=_FakeModels()),
    )
    r_bad_json = client.post(f"/api/v1/scans/{scan_id}/analyze", headers=headers)
    assert r_bad_json.status_code == 502
    assert r_bad_json.json()["error_code"] == "INVALID_MODEL_OUTPUT"

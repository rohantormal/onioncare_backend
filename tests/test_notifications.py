"""Phase 8 Pytest suite for Notifications, Device Tokens, Preferences, Reminders, and FCM."""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.device_token import DeviceToken
from app.models.disease import Disease
from app.models.notification import Notification
from app.models.notification_delivery_log import NotificationDeliveryLog
from app.models.reminder import Reminder
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.spray_recommendation import SprayRecommendation
from app.models.user import User
from app.services import notification_service
from app.services.firebase_service import FCMDeliveryResult
from app.tasks.reminder_worker import process_due_reminders
from app.utils.security import hash_password
from app.utils.timezone_utils import is_within_quiet_hours, to_utc_datetime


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


def _create_user_and_login(
    client: TestClient,
    db_session: Session,
    email: str,
    mobile: str,
    role: str = "farmer",
    preferred_language: str = "Marathi",
) -> tuple[User, dict]:
    user = User(
        full_name=f"User {role}",
        email=email,
        mobile_number=mobile,
        hashed_password=hash_password(PASSWORD),
        preferred_language=preferred_language,
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return user, login.json()["data"]


def test_device_token_registration_dedup_and_isolation(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify device token registration, duplicate refresh, masking, deactivation, and isolation."""
    _, farmer_a = _create_user_and_login(
        client, db_session, "dev.a@example.com", "9866000001"
    )
    _, farmer_b = _create_user_and_login(
        client, db_session, "dev.b@example.com", "9866000002"
    )
    headers_a = {"Authorization": f"Bearer {farmer_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {farmer_b['access_token']}"}

    raw_token = "fcm_sample_device_token_abcdef123456"
    reg = client.post(
        "/api/v1/notifications/device-tokens",
        json={"device_token": raw_token, "platform": "android"},
        headers=headers_a,
    )
    assert reg.status_code == 201
    token_id = reg.json()["data"]["id"]
    assert reg.json()["data"]["token_preview"] == "...123456"
    assert raw_token not in reg.text

    # Duplicate registration updates same token without error
    dup = client.post(
        "/api/v1/notifications/device-tokens",
        json={"device_token": raw_token, "platform": "ios"},
        headers=headers_a,
    )
    assert dup.status_code == 201
    assert dup.json()["data"]["id"] == token_id
    assert dup.json()["data"]["platform"] == "ios"

    listed = client.get("/api/v1/notifications/device-tokens", headers=headers_a)
    assert len(listed.json()["data"]) == 1

    # Farmer B cannot delete Farmer A's device token
    assert (
        client.delete(
            f"/api/v1/notifications/device-tokens/{token_id}", headers=headers_b
        ).status_code
        == 404
    )

    # Farmer A deactivates token
    assert (
        client.delete(
            f"/api/v1/notifications/device-tokens/{token_id}", headers=headers_a
        ).status_code
        == 200
    )
    listed_after = client.get("/api/v1/notifications/device-tokens", headers=headers_a)
    assert listed_after.json()["data"][0]["is_active"] is False


def test_notifications_crud_read_all_unread_and_preferences(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify notification listing, read/unread state, read-all, delete, preferences, and isolation."""
    user_a, auth_a = _create_user_and_login(
        client, db_session, "notif.a@example.com", "9866000011"
    )
    _, auth_b = _create_user_and_login(
        client, db_session, "notif.b@example.com", "9866000012"
    )
    headers_a = {"Authorization": f"Bearer {auth_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {auth_b['access_token']}"}

    n1 = Notification(
        user_id=user_a.id,
        title="Scan Complete",
        message="तुमच्या कांद्याच्या पानाचे स्कॅन पूर्ण झाले आहे.",
        notification_type="scan_completed",
        language="Marathi",
    )
    n2 = Notification(
        user_id=user_a.id,
        title="Crop Tip",
        message="Maintain proper field drainage.",
        notification_type="crop_tip",
        language="English",
    )
    db_session.add_all([n1, n2])
    db_session.flush()

    assert (
        client.get("/api/v1/notifications/unread-count", headers=headers_a).json()[
            "data"
        ]["unread_count"]
        == 2
    )
    assert (
        client.get("/api/v1/notifications/unread-count", headers=headers_b).json()[
            "data"
        ]["unread_count"]
        == 0
    )

    # User B cannot access User A's notification
    assert client.get(f"/api/v1/notifications/{n1.id}", headers=headers_b).status_code == 404

    # Mark n1 read
    read_one = client.patch(f"/api/v1/notifications/{n1.id}/read", headers=headers_a)
    assert read_one.status_code == 200
    assert read_one.json()["data"]["is_read"] is True
    assert read_one.json()["data"]["read_at"] is not None

    # Mark all read
    assert client.patch("/api/v1/notifications/read-all", headers=headers_a).status_code == 200
    assert (
        client.get("/api/v1/notifications/unread-count", headers=headers_a).json()[
            "data"
        ]["unread_count"]
        == 0
    )

    # Delete n2
    assert client.delete(f"/api/v1/notifications/{n2.id}", headers=headers_a).status_code == 200
    assert client.get(f"/api/v1/notifications/{n2.id}", headers=headers_a).status_code == 404

    # Preferences validation & update
    assert (
        client.put(
            "/api/v1/notifications/preferences",
            json={"timezone": "Invalid/Zone"},
            headers=headers_a,
        ).status_code
        == 422
    )
    pref_resp = client.put(
        "/api/v1/notifications/preferences",
        json={
            "push_enabled": True,
            "spray_reminders_enabled": False,
            "preferred_language": "Marathi",
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "06:00",
            "timezone": "Asia/Kolkata",
        },
        headers=headers_a,
    )
    assert pref_resp.status_code == 200
    assert pref_resp.json()["data"]["spray_reminders_enabled"] is False
    assert pref_resp.json()["data"]["timezone"] == "Asia/Kolkata"


def test_timezone_conversion_and_quiet_hours() -> None:
    """Verify Asia/Kolkata to UTC conversion and overnight quiet-hours calculation."""
    local_dt = datetime(2026, 11, 10, 8, 30)  # 08:30 IST = 03:00 UTC
    utc_dt = to_utc_datetime(local_dt, "Asia/Kolkata")
    assert utc_dt.hour == 3 and utc_dt.minute == 0
    assert utc_dt.tzinfo == timezone.utc

    # 23:30 IST = 18:00 UTC -> inside 22:00-06:00 IST quiet hours
    assert (
        is_within_quiet_hours(
            datetime(2026, 11, 10, 18, 0, tzinfo=timezone.utc),
            "Asia/Kolkata",
            "22:00",
            "06:00",
        )
        is True
    )
    # 10:00 IST = 04:30 UTC -> outside 22:00-06:00 IST quiet hours
    assert (
        is_within_quiet_hours(
            datetime(2026, 11, 10, 4, 30, tzinfo=timezone.utc),
            "Asia/Kolkata",
            "22:00",
            "06:00",
        )
        is False
    )


def test_disease_alerts_suppression_and_fcm_mock_handling(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify scan alert creation, low-confidence/failed suppression, and mocked FCM handling."""
    user = User(
        full_name="Alert Farmer",
        email="alert@example.com",
        hashed_password=hash_password(PASSWORD),
        preferred_language="Marathi",
        role="farmer",
        is_active=True,
    )
    purple = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        description="Fungal foliar blotch.",
        symptoms="Purple lesions.",
    )
    db_session.add_all([user, purple])
    db_session.flush()

    token = DeviceToken(
        user_id=user.id,
        device_token="valid_token_1234567890",
        platform="android",
        is_active=True,
    )
    bad_token = DeviceToken(
        user_id=user.id,
        device_token="unregistered_token_12345",
        platform="android",
        is_active=True,
    )
    db_session.add_all([token, bad_token])
    db_session.flush()

    # 1. Failed scan produces NO notification
    failed_scan = Scan(
        user_id=user.id,
        image_path="uploads/secret_internal_path.jpg",
        image_url="/uploads/secret.jpg",
        status="failed",
    )
    db_session.add(failed_scan)
    db_session.flush()
    assert notification_service.create_scan_notification(db_session, user, failed_scan, None) is None

    # 2. Low-confidence scan produces scan_completed uncertain notice, NOT disease_alert
    low_scan = Scan(
        user_id=user.id,
        image_path="uploads/low.jpg",
        image_url="/uploads/low.jpg",
        status="completed",
    )
    db_session.add(low_scan)
    db_session.flush()
    low_res = ScanResult(
        scan_id=low_scan.id,
        disease_id=purple.id,
        confidence_score=0.35,
        prediction_status="low_confidence",
    )
    low_res.disease = purple
    db_session.add(low_res)
    db_session.flush()

    # Mock FCM to return sent for first token and invalid_token for second
    def fake_send(device_token: str, title: str, body: str, data=None):
        if "unregistered" in device_token:
            return FCMDeliveryResult(status="invalid_token", error_code="UNREGISTERED")
        return FCMDeliveryResult(status="sent", provider_message_id="fcm_msg_001")

    monkeypatch.setattr("app.services.firebase_service.send_fcm_message", fake_send)

    low_notif = notification_service.create_scan_notification(db_session, user, low_scan, low_res)
    assert low_notif is not None
    assert low_notif.notification_type == "scan_completed"
    assert "अनिश्चित" in low_notif.title
    assert "secret_internal_path" not in low_notif.message

    # Unregistered token must now be deactivated
    db_session.refresh(bad_token)
    assert bad_token.is_active is False

    # 3. Confident disease scan produces Marathi disease_alert
    ok_scan = Scan(
        user_id=user.id,
        image_path="uploads/ok.jpg",
        image_url="/uploads/ok.jpg",
        status="completed",
    )
    db_session.add(ok_scan)
    db_session.flush()
    ok_res = ScanResult(
        scan_id=ok_scan.id,
        disease_id=purple.id,
        confidence_score=0.92,
        prediction_status="completed",
    )
    ok_res.disease = purple
    db_session.add(ok_res)
    db_session.flush()

    alert_notif = notification_service.create_scan_notification(db_session, user, ok_scan, ok_res)
    assert alert_notif is not None
    assert alert_notif.notification_type == "disease_alert"
    assert "Purple Blotch" in alert_notif.title
    assert alert_notif.status == "sent"


def test_reminders_safety_and_worker_idempotency_and_retries(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify reminder safety rules, cancel, duplicate prevention, and retry handling."""
    user, auth = _create_user_and_login(
        client, db_session, "rem.farmer@example.com", "9866000021"
    )
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    purple = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        description="Fungal disease.",
        symptoms="Purple spots.",
    )
    db_session.add(purple)
    db_session.flush()

    unverified_spray = SprayRecommendation(
        disease_id=purple.id,
        product_name="Unverified Spray",
        active_ingredient="Pending",
        dosage="TBD",
        dosage_unit="ml/L",
        application_method="Pending verification.",
        is_verified=False,
        is_active=True,
    )
    verified_spray = SprayRecommendation(
        disease_id=purple.id,
        product_name="Verified Spray",
        active_ingredient="Verified Ingredient",
        dosage="Per label",
        dosage_unit="ml/L",
        application_method="Apply per label.",
        source_reference="CIBRC Label Fixture",
        is_verified=True,
        is_active=True,
    )
    db_session.add_all([unverified_spray, verified_spray])
    db_session.flush()

    due_time = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()

    # Unverified spray reminder must be rejected
    bad_rem = client.post(
        "/api/v1/reminders",
        json={
            "title": "Unsafe Spray",
            "reminder_type": "spray_reminder",
            "spray_recommendation_id": str(unverified_spray.id),
            "scheduled_at": due_time,
            "timezone": "Asia/Kolkata",
        },
        headers=headers,
    )
    assert bad_rem.status_code == 400
    assert bad_rem.json()["error_code"] == "UNVERIFIED_SPRAY_RECOMMENDATION"

    # Verified spray reminder succeeds
    ok_rem = client.post(
        "/api/v1/reminders",
        json={
            "title": "Morning Spray Check",
            "reminder_type": "spray_reminder",
            "spray_recommendation_id": str(verified_spray.id),
            "scheduled_at": due_time,
            "timezone": "Asia/Kolkata",
        },
        headers=headers,
    )
    assert ok_rem.status_code == 201
    rem_id = uuid.UUID(ok_rem.json()["data"]["id"])

    # Cancelled reminder must not be dispatched
    cancel_rem = client.post(
        "/api/v1/reminders",
        json={
            "title": "Cancelled Irrigation",
            "reminder_type": "irrigation_reminder",
            "scheduled_at": due_time,
            "timezone": "Asia/Kolkata",
        },
        headers=headers,
    )
    cancel_id = cancel_rem.json()["data"]["id"]
    assert client.patch(f"/api/v1/reminders/{cancel_id}/cancel", headers=headers).status_code == 200

    # Process due reminders -> only ok_rem is processed
    stats1 = process_due_reminders(db_session)
    assert stats1["processed"] == 1
    assert stats1["sent"] == 1

    # Manually force status back to scheduled with same scheduled_at to test duplicate prevention
    rem_row = db_session.get(Reminder, rem_id)
    assert rem_row is not None
    rem_row.status = "scheduled"
    db_session.flush()

    stats2 = process_due_reminders(db_session)
    assert stats2["skipped_duplicate"] == 1
    assert (
        db_session.query(Notification)
        .filter(Notification.related_reminder_id == rem_id)
        .count()
        == 1
    )

    # Test retry behavior on worker exception
    retry_rem = Reminder(
        user_id=user.id,
        title="Retry Test",
        reminder_type="crop_inspection",
        scheduled_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        timezone="Asia/Kolkata",
        status="scheduled",
    )
    db_session.add(retry_rem)
    db_session.flush()

    def boom(*args, **kwargs):
        raise RuntimeError("Simulated transient failure")

    monkeypatch.setattr("app.tasks.reminder_worker.dispatch_push_for_notification", boom)
    stats3 = process_due_reminders(db_session)
    assert stats3["failed"] == 1
    db_session.refresh(retry_rem)
    assert retry_rem.retry_count == 1
    assert retry_rem.status == "scheduled"


def test_admin_notifications_and_fcm_unconfigured_status(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify admin notification endpoints require admin role and report FCM not_configured honestly."""
    farmer, farmer_auth = _create_user_and_login(
        client, db_session, "adm.notif.f@example.com", "9866000031", role="farmer"
    )
    _, admin_auth = _create_user_and_login(
        client, db_session, "adm.notif.a@example.com", "9866000032", role="admin"
    )
    farmer_headers = {"Authorization": f"Bearer {farmer_auth['access_token']}"}
    admin_headers = {"Authorization": f"Bearer {admin_auth['access_token']}"}

    assert (
        client.post(
            "/api/v1/notifications/device-tokens",
            json={"device_token": "farmer_fcm_token_xyz12345", "platform": "android"},
            headers=farmer_headers,
        ).status_code
        == 201
    )

    payload = {
        "user_id": str(farmer.id),
        "title": "System Advisory",
        "message": "Check weather before spraying.",
        "notification_type": "admin_announcement",
        "language": "English",
        "send_push": True,
    }
    assert client.post("/api/v1/admin/notifications", json=payload).status_code == 401
    assert (
        client.post(
            "/api/v1/admin/notifications", json=payload, headers=farmer_headers
        ).status_code
        == 403
    )

    sent = client.post(
        "/api/v1/admin/notifications", json=payload, headers=admin_headers
    )
    assert sent.status_code == 201

    logs = client.get(
        "/api/v1/admin/notifications/delivery-logs", headers=admin_headers
    )
    assert logs.status_code == 200
    assert logs.json()["data"]["items"][0]["delivery_status"] == "not_configured"
    assert logs.json()["data"]["items"][0]["error_code"] == "FCM_DISABLED"

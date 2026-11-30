"""Phase 9 Pytest suite: Security Hardening, Authorization Matrix, Rate Limiting & Performance."""

from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import engine, get_db
from app.main import app
from app.middleware.security import parse_rate_limit, rate_limiter
from app.models.user import User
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
) -> dict:
    user = User(
        full_name=f"Sec {role}",
        email=email,
        mobile_number=mobile,
        hashed_password=hash_password(PASSWORD),
        preferred_language="English",
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    res = client.post("/api/v1/auth/login", json={"identifier": email, "password": PASSWORD})
    assert res.status_code == 200
    return res.json()["data"]


def test_security_headers_request_id_and_hsts(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify OWASP response headers, sanitized X-Request-ID, auth no-store, and HSTS in prod."""
    r = client.get("/api/v1/health", headers={"X-Request-ID": "valid-req-id-12345"})
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert r.headers["x-xss-protection"] == "0"
    assert r.headers["x-request-id"] == "valid-req-id-12345"
    assert float(r.headers["x-process-time-ms"]) >= 0.0

    # Unsafe X-Request-ID value is rejected and replaced with a clean UUID
    r_bad = client.get("/api/v1/health", headers={"X-Request-ID": "<script>alert(1)</script>"})
    assert r_bad.headers["x-request-id"] != "<script>alert(1)</script>"
    assert len(r_bad.headers["x-request-id"]) == 36

    # Auth responses disable caching and prod sets Strict-Transport-Security
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    r_auth = client.post("/api/v1/auth/login", json={"identifier": "nobody@example.com", "password": "wrong"})
    assert r_auth.status_code == 401
    assert r_auth.headers["cache-control"] == "no-store"
    assert "max-age=31536000" in r_auth.headers["strict-transport-security"]


def test_rate_limiting_enforcement_on_auth_routes(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sliding-window rate limiter blocks auth bursts cleanly with HTTP 429 and Retry-After."""
    assert parse_rate_limit("10/minute") == (10, 60)
    assert parse_rate_limit("5/second") == (5, 1)

    settings = get_settings()
    rate_limiter.reset()
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_AUTH", "3/minute")

    try:
        for idx in range(3):
            resp = client.post(
                "/api/v1/auth/login",
                json={"identifier": f"rl{idx}@example.com", "password": "InvalidPassword1!"},
            )
            assert resp.status_code == 401

        blocked = client.post(
            "/api/v1/auth/login",
            json={"identifier": "rl3@example.com", "password": "InvalidPassword1!"},
        )
        assert blocked.status_code == 429
        body = blocked.json()
        assert body["success"] is False
        assert body["error_code"] == "TOO_MANY_REQUESTS"
        assert int(blocked.headers["retry-after"]) >= 1
    finally:
        rate_limiter.reset()


def test_auth_and_admin_rbac_matrix_and_error_envelopes(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify all private endpoints enforce 401 and all admin endpoints reject farmers with 403."""
    protected_gets = [
        "/api/v1/auth/me",
        "/api/v1/users/profile",
        "/api/v1/dashboard",
        "/api/v1/farms",
        "/api/v1/history",
        "/api/v1/analytics/dashboard",
        "/api/v1/analytics/diseases",
        "/api/v1/analytics/confidence",
        "/api/v1/reports/scans",
        "/api/v1/reports/recommendations",
        "/api/v1/notifications",
        "/api/v1/notifications/preferences",
        "/api/v1/reminders",
        "/api/v1/recommendations/fertilizers",
        "/api/v1/recommendations/history",
    ]
    for path in protected_gets:
        r = client.get(path)
        assert r.status_code == 401, f"Expected 401 for {path}, got {r.status_code}"
        assert r.json()["success"] is False

    farmer_auth = _create_user_and_login(client, db_session, "rbac_farmer@example.com", "+919000000901", "farmer")
    farmer_headers = {"Authorization": f"Bearer {farmer_auth['access_token']}"}

    admin_gets = [
        "/api/v1/admin/analytics/dashboard",
        "/api/v1/admin/analytics/diseases",
        "/api/v1/admin/analytics/users",
        "/api/v1/admin/notifications",
        "/api/v1/admin/notifications/delivery-logs",
    ]
    for path in admin_gets:
        r = client.get(path, headers=farmer_headers)
        assert r.status_code == 403, f"Expected 403 for {path}, got {r.status_code}"
        assert r.json()["error_code"] == "FORBIDDEN"

    # Admin POSTs also blocked for regular farmer role
    assert (
        client.post(
            "/api/v1/admin/notifications",
            headers=farmer_headers,
            json={"title": "Test", "message": "Test", "language": "English"},
        ).status_code
        == 403
    )


def test_sql_injection_resilience_and_zero_secret_leakage(
    client: TestClient,
) -> None:
    """Verify SQL injection payloads in search params fail safely and no secrets leak anywhere."""
    settings = get_settings()
    sqli_payload = "' OR 1=1; DROP TABLE users; --"
    for endpoint in [
        "/api/v1/diseases/search",
        "/api/v1/fertilizers/search",
        "/api/v1/crop-tips",
    ]:
        param_name = "search" if endpoint.endswith("crop-tips") else "q"
        resp = client.get(endpoint, params={param_name: sqli_payload})
        assert resp.status_code == 200, resp.text
        assert resp.json()["success"] is True

    # Ensure no configured secrets leak in public info, OpenAPI schema, or validation errors
    sensitive_values = [
        val
        for val in [settings.JWT_SECRET_KEY, settings.DB_PASSWORD, settings.GEMINI_API_KEY]
        if val and len(val) >= 6
    ]
    surfaces = [
        client.get("/api/v1/health").text,
        client.get("/api/v1/app-info").text,
        client.get("/openapi.json").text,
        client.post("/api/v1/auth/register", json={}).text,
    ]
    for surface in surfaces:
        for secret in sensitive_values:
            assert secret not in surface


def test_concurrent_read_endpoints_latency_and_stability(
    client: TestClient,
    db_session: Session,
) -> None:
    """Run concurrent read bursts against analytics, notifications, and public endpoints."""
    farmer = _create_user_and_login(client, db_session, "perf_farmer@example.com", "+919000000902", "farmer")
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    targets = [
        ("/api/v1/health", None),
        ("/api/v1/diseases", None),
        ("/api/v1/dashboard", headers),
        ("/api/v1/analytics/dashboard", headers),
        ("/api/v1/notifications", headers),
    ]

    def _hit(target: tuple[str, dict | None]) -> tuple[int, float]:
        path, hdrs = target
        t0 = time.perf_counter()
        resp = client.get(path, headers=hdrs)
        return resp.status_code, time.perf_counter() - t0

    workload = targets * 4  # 20 concurrent requests
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(_hit, workload))

    assert all(code == 200 for code, _ in results)
    max_latency = max(elapsed for _, elapsed in results)
    assert max_latency < 2.5, f"Unexpectedly slow endpoint latency: {max_latency:.2f}s"

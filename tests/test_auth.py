"""Phase 3 Pytest suite for authentication, JWT rotation, and password management."""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.utils.security import create_access_token, create_refresh_token, hash_password


VALID_PASSWORD = "StrongPassword@123"
NEW_PASSWORD = "NewStrongPassword@456"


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


def _register_sample_user(
    client: TestClient,
    email: str | None = "farmer@example.com",
    mobile_number: str | None = "9876543210",
    password: str = VALID_PASSWORD,
    full_name: str = "Test Farmer",
    preferred_language: str = "Marathi",
) -> dict:
    payload = {
        "full_name": full_name,
        "password": password,
        "preferred_language": preferred_language,
    }
    if email is not None:
        payload["email"] = email
    if mobile_number is not None:
        payload["mobile_number"] = mobile_number
    return client.post("/api/v1/auth/register", json=payload)


# ----------------------------------------------------------------------
# Registration Tests
# ----------------------------------------------------------------------


def test_register_success(client: TestClient) -> None:
    """Verify successful registration returns 201 and safe user fields."""
    response = _register_sample_user(client)
    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Registration successful"
    assert body["data"]["full_name"] == "Test Farmer"
    assert body["data"]["email"] == "farmer@example.com"
    assert body["data"]["mobile_number"] == "9876543210"
    assert body["data"]["preferred_language"] == "Marathi"
    assert "hashed_password" not in body["data"]
    assert "password" not in body["data"]
    assert uuid.UUID(body["data"]["id"])


def test_register_duplicate_email(client: TestClient) -> None:
    """Verify duplicate email registration is rejected with HTTP 409."""
    assert _register_sample_user(client).status_code == 201
    dup = _register_sample_user(
        client,
        email="FARMER@example.com",
        mobile_number="9876543211",
    )
    assert dup.status_code == 409
    assert dup.json()["success"] is False
    assert dup.json()["error_code"] == "DUPLICATE_EMAIL"


def test_register_duplicate_mobile(client: TestClient) -> None:
    """Verify duplicate Indian mobile registration (including +91 prefix) returns HTTP 409."""
    assert _register_sample_user(client).status_code == 201
    dup = _register_sample_user(
        client,
        email="other@example.com",
        mobile_number="+919876543210",
    )
    assert dup.status_code == 409
    assert dup.json()["success"] is False
    assert dup.json()["error_code"] == "DUPLICATE_MOBILE"


def test_register_invalid_email(client: TestClient) -> None:
    """Verify invalid email format is rejected with HTTP 422."""
    response = _register_sample_user(client, email="not-an-email")
    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"


def test_register_missing_login_identifier(client: TestClient) -> None:
    """Verify registration fails when neither email nor mobile_number is provided."""
    response = _register_sample_user(client, email=None, mobile_number=None)
    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "weak_pw",
    [
        "short1!",
        "alllowercase123!",
        "ALLUPPERCASE123!",
        "NoDigitsHere!",
        "NoSpecialChar123",
    ],
)
def test_register_weak_password(client: TestClient, weak_pw: str) -> None:
    """Verify weak passwords are rejected with HTTP 422."""
    response = _register_sample_user(client, password=weak_pw)
    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"


# ----------------------------------------------------------------------
# Login Tests
# ----------------------------------------------------------------------


def test_login_with_email_success(client: TestClient) -> None:
    """Verify login using email returns access and refresh tokens."""
    _register_sample_user(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Login successful"
    assert body["data"]["token_type"] == "bearer"
    assert body["data"]["expires_in"] > 0
    assert body["data"]["access_token"]
    assert body["data"]["refresh_token"]
    assert body["data"]["user"]["email"] == "farmer@example.com"
    assert "token_hash" not in body["data"]


def test_login_with_mobile_success(client: TestClient) -> None:
    """Verify login using Indian mobile number succeeds."""
    _register_sample_user(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "9876543210", "password": VALID_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["data"]["user"]["mobile_number"] == "9876543210"


def test_login_wrong_password(client: TestClient) -> None:
    """Verify wrong password returns HTTP 401 INVALID_CREDENTIALS."""
    _register_sample_user(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": "WrongPassword@1"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_CREDENTIALS"


def test_login_unknown_user(client: TestClient) -> None:
    """Verify unknown identifier returns HTTP 401 INVALID_CREDENTIALS."""
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "nobody@example.com", "password": VALID_PASSWORD},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_CREDENTIALS"


def test_login_inactive_user(client: TestClient, db_session: Session) -> None:
    """Verify inactive user account cannot log in (HTTP 403)."""
    inactive = User(
        full_name="Inactive Farmer",
        email="inactive@example.com",
        hashed_password=hash_password(VALID_PASSWORD),
        is_active=False,
    )
    db_session.add(inactive)
    db_session.flush()

    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "inactive@example.com", "password": VALID_PASSWORD},
    )
    assert response.status_code == 403
    assert response.json()["error_code"] == "INACTIVE_USER"


# ----------------------------------------------------------------------
# JWT Validation & Current User Tests
# ----------------------------------------------------------------------


def test_get_current_user_with_valid_token(client: TestClient) -> None:
    """Verify GET /api/v1/auth/me succeeds with a valid access token."""
    _register_sample_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    access_token = login_resp.json()["data"]["access_token"]

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 200
    body = me_resp.json()
    assert body["success"] is True
    assert body["data"]["email"] == "farmer@example.com"
    assert "hashed_password" not in body["data"]


def test_expired_access_token_rejected(client: TestClient) -> None:
    """Verify expired access token returns HTTP 401 TOKEN_EXPIRED."""
    expired = create_access_token(
        data={"sub": str(uuid.uuid4())},
        expires_delta=timedelta(seconds=-10),
    )
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_EXPIRED"


def test_invalid_access_token_rejected(client: TestClient) -> None:
    """Verify malformed JWT returns HTTP 401 INVALID_TOKEN."""
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.valid.jwt"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_TOKEN"


def test_wrong_token_type_rejected(client: TestClient) -> None:
    """Verify using a refresh token as an access token returns HTTP 401."""
    _register_sample_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    refresh_token = login_resp.json()["data"]["refresh_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_TOKEN_TYPE"


# ----------------------------------------------------------------------
# Refresh Token Rotation & Logout Tests
# ----------------------------------------------------------------------


def test_refresh_token_rotation_and_reuse_detection(client: TestClient) -> None:
    """Verify refresh rotation issues new tokens and blocks reuse of the old token."""
    _register_sample_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    first_refresh = login_resp.json()["data"]["refresh_token"]

    rotate_resp = client.post(
        "/api/v1/auth/refresh-token",
        json={"refresh_token": first_refresh},
    )
    assert rotate_resp.status_code == 200
    second_refresh = rotate_resp.json()["data"]["refresh_token"]
    assert second_refresh != first_refresh

    # Reusing the rotated (now revoked) first refresh token must fail
    reuse_resp = client.post(
        "/api/v1/auth/refresh-token",
        json={"refresh_token": first_refresh},
    )
    assert reuse_resp.status_code == 401
    assert reuse_resp.json()["error_code"] == "REVOKED_REFRESH_TOKEN"

    # Reuse detection should also revoke the active successor token
    successor_resp = client.post(
        "/api/v1/auth/refresh-token",
        json={"refresh_token": second_refresh},
    )
    assert successor_resp.status_code == 401
    assert successor_resp.json()["error_code"] == "REVOKED_REFRESH_TOKEN"


def test_expired_refresh_token_rejected(client: TestClient) -> None:
    """Verify expired refresh token returns HTTP 401 TOKEN_EXPIRED."""
    expired_refresh = create_refresh_token(
        data={"sub": str(uuid.uuid4())},
        expires_delta=timedelta(seconds=-10),
    )
    response = client.post(
        "/api/v1/auth/refresh-token",
        json={"refresh_token": expired_refresh},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_EXPIRED"


def test_revoked_refresh_token_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify manually revoked refresh token returns HTTP 401 REVOKED_REFRESH_TOKEN."""
    _register_sample_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    refresh_token = login_resp.json()["data"]["refresh_token"]

    stored = db_session.query(RefreshToken).one()
    stored.revoked_at = datetime.now(timezone.utc)
    db_session.flush()

    response = client.post(
        "/api/v1/auth/refresh-token",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "REVOKED_REFRESH_TOKEN"


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    """Verify logout revokes refresh token so it can no longer be refreshed."""
    _register_sample_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    tokens = login_resp.json()["data"]

    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json()["success"] is True

    refresh_resp = client.post(
        "/api/v1/auth/refresh-token",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_resp.status_code == 401
    assert refresh_resp.json()["error_code"] == "REVOKED_REFRESH_TOKEN"


# ----------------------------------------------------------------------
# Forgot / Reset / Change Password Tests
# ----------------------------------------------------------------------


def test_forgot_and_reset_password_flow(client: TestClient) -> None:
    """Verify forgot-password hides account existence and reset-password is single-use."""
    _register_sample_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    old_refresh = login_resp.json()["data"]["refresh_token"]

    # Unknown account must return same success shape with data=None
    unknown_resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"identifier": "unknown@example.com"},
    )
    assert unknown_resp.status_code == 200
    assert unknown_resp.json()["success"] is True
    assert unknown_resp.json()["data"] is None

    # Known account in local development returns dev_reset_token
    forgot_resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"identifier": "farmer@example.com"},
    )
    assert forgot_resp.status_code == 200
    reset_token = forgot_resp.json()["data"]["dev_reset_token"]
    assert reset_token

    # Reset password succeeds
    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"reset_token": reset_token, "new_password": NEW_PASSWORD},
    )
    assert reset_resp.status_code == 200
    assert reset_resp.json()["message"] == "Password reset successful"

    # Reusing the same reset token must fail
    reuse_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"reset_token": reset_token, "new_password": "AnotherStrong@789"},
    )
    assert reuse_reset.status_code == 400
    assert reuse_reset.json()["error_code"] == "INVALID_RESET_TOKEN"

    # Old refresh token must be revoked after password reset
    old_refresh_resp = client.post(
        "/api/v1/auth/refresh-token",
        json={"refresh_token": old_refresh},
    )
    assert old_refresh_resp.status_code == 401

    # Login with new password succeeds; old password fails
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "farmer@example.com", "password": NEW_PASSWORD},
        ).status_code
        == 200
    )


def test_forgot_password_hides_token_in_production(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify dev_reset_token is never returned when ENVIRONMENT=production."""
    _register_sample_user(client)
    monkeypatch.setattr("app.services.auth_service.settings.ENVIRONMENT", "production")

    resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"identifier": "farmer@example.com"},
    )
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert resp.json()["data"] is None


def test_change_password_flow(client: TestClient) -> None:
    """Verify authenticated password change validates current password and revokes refresh tokens."""
    _register_sample_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "farmer@example.com", "password": VALID_PASSWORD},
    )
    tokens = login_resp.json()["data"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    wrong_current = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "Wrong@123", "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert wrong_current.status_code == 401
    assert wrong_current.json()["error_code"] == "INVALID_CURRENT_PASSWORD"

    ok_resp = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": VALID_PASSWORD, "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert ok_resp.status_code == 200

    # Existing refresh token should be revoked
    assert (
        client.post(
            "/api/v1/auth/refresh-token",
            json={"refresh_token": tokens["refresh_token"]},
        ).status_code
        == 401
    )

    # New password works for login
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "farmer@example.com", "password": NEW_PASSWORD},
        ).status_code
        == 200
    )

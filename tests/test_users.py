"""Phase 3 Pytest suite for protected user profile endpoints and data isolation."""

from collections.abc import Generator

from fastapi import Depends
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.user import User
from app.utils.dependencies import require_roles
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


def _create_and_login_user(
    client: TestClient,
    full_name: str,
    email: str,
    mobile_number: str,
) -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "mobile_number": mobile_number,
            "password": PASSWORD,
            "preferred_language": "English",
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return login.json()["data"]


def test_profile_requires_authentication(client: TestClient) -> None:
    """Verify unauthenticated requests to /users/profile receive HTTP 401."""
    response = client.get("/api/v1/users/profile")
    assert response.status_code == 401
    assert response.json()["success"] is False
    assert response.json()["error_code"] == "UNAUTHORIZED"


def test_get_and_update_own_profile(client: TestClient) -> None:
    """Verify authenticated farmer can read and update allowed profile fields."""
    auth_data = _create_and_login_user(
        client,
        full_name="Suresh Deshmukh",
        email="suresh@example.com",
        mobile_number="9876543210",
    )
    headers = {"Authorization": f"Bearer {auth_data['access_token']}"}

    get_resp = client.get("/api/v1/users/profile", headers=headers)
    assert get_resp.status_code == 200
    profile = get_resp.json()["data"]
    assert profile["full_name"] == "Suresh Deshmukh"
    assert profile["email"] == "suresh@example.com"
    assert "hashed_password" not in profile

    put_resp = client.put(
        "/api/v1/users/profile",
        json={
            "full_name": "Suresh K. Deshmukh",
            "preferred_language": "Hindi",
            "mobile_number": "9876500001",
        },
        headers=headers,
    )
    assert put_resp.status_code == 200
    updated = put_resp.json()["data"]
    assert updated["full_name"] == "Suresh K. Deshmukh"
    assert updated["preferred_language"] == "Hindi"
    assert updated["mobile_number"] == "9876500001"


def test_profile_update_rejects_protected_fields(client: TestClient) -> None:
    """Verify users cannot modify id, hashed_password, is_active, or role fields."""
    auth_data = _create_and_login_user(
        client,
        full_name="Protected Farmer",
        email="protected@example.com",
        mobile_number="9876543212",
    )
    headers = {"Authorization": f"Bearer {auth_data['access_token']}"}

    for forbidden_payload in [
        {"is_active": False},
        {"hashed_password": "tampered"},
        {"id": "00000000-0000-0000-0000-000000000000"},
        {"role": "admin"},
    ]:
        resp = client.put("/api/v1/users/profile", json=forbidden_payload, headers=headers)
        assert resp.status_code == 422
        assert resp.json()["error_code"] == "VALIDATION_ERROR"


def test_user_data_isolation(client: TestClient) -> None:
    """Verify two authenticated users only ever access and modify their own profile."""
    user_a = _create_and_login_user(
        client,
        full_name="Farmer A",
        email="farmer.a@example.com",
        mobile_number="9811111111",
    )
    user_b = _create_and_login_user(
        client,
        full_name="Farmer B",
        email="farmer.b@example.com",
        mobile_number="9822222222",
    )

    resp_a = client.get(
        "/api/v1/users/profile",
        headers={"Authorization": f"Bearer {user_a['access_token']}"},
    )
    resp_b = client.get(
        "/api/v1/users/profile",
        headers={"Authorization": f"Bearer {user_b['access_token']}"},
    )

    assert resp_a.json()["data"]["email"] == "farmer.a@example.com"
    assert resp_b.json()["data"]["email"] == "farmer.b@example.com"

    # User B cannot claim User A's mobile number
    conflict_resp = client.put(
        "/api/v1/users/profile",
        json={"mobile_number": "9811111111"},
        headers={"Authorization": f"Bearer {user_b['access_token']}"},
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["error_code"] == "DUPLICATE_MOBILE"


def test_role_dependency_forbids_unauthorized_role(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify `require_roles('admin')` returns HTTP 403 for standard farmer accounts."""
    farmer = User(
        full_name="Standard Farmer",
        email="rolecheck@example.com",
        hashed_password=hash_password(PASSWORD),
        is_active=True,
    )
    db_session.add(farmer)
    db_session.flush()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": "rolecheck@example.com", "password": PASSWORD},
    )
    access_token = login_resp.json()["data"]["access_token"]

    # Temporarily verify role checker directly against FastAPI dependency system
    checker = require_roles("admin")
    with pytest.raises(Exception) as exc_info:
        checker(current_user=farmer)
    assert getattr(exc_info.value, "status_code", None) == 403
    assert getattr(exc_info.value, "error_code", None) == "FORBIDDEN"

    # Verify farmer route succeeds with same token
    assert (
        client.get(
            "/api/v1/users/profile",
            headers={"Authorization": f"Bearer {access_token}"},
        ).status_code
        == 200
    )


def test_update_language_preference(client: TestClient) -> None:
    """Verify language preference update enforces JWT auth and allowed values."""
    assert (
        client.put(
            "/api/v1/users/language",
            json={"preferred_language": "Marathi"},
        ).status_code
        == 401
    )

    auth_data = _create_and_login_user(
        client,
        full_name="Lang Farmer",
        email="lang@example.com",
        mobile_number="9833333333",
    )
    headers = {"Authorization": f"Bearer {auth_data['access_token']}"}

    invalid = client.put(
        "/api/v1/users/language",
        json={"preferred_language": "Spanish"},
        headers=headers,
    )
    assert invalid.status_code == 422

    ok = client.put(
        "/api/v1/users/language",
        json={"preferred_language": "Marathi"},
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["data"]["preferred_language"] == "Marathi"

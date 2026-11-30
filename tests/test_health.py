"""Phase 1 smoke tests for OnionCare AI configuration and health endpoints."""

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_endpoint() -> None:
    """Verify the root endpoint returns service metadata."""
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["service"] == "OnionCare AI"
    assert payload["data"]["docs_url"] == "/docs"


def test_health_endpoint() -> None:
    """Verify the Phase 1 health check endpoint returns ok status."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["message"] == "Service is healthy"
    assert payload["data"]["status"] == "ok"
    assert payload["data"]["storage_backend"] == "local"


def test_swagger_docs_available() -> None:
    """Verify Swagger UI and OpenAPI schema are accessible."""
    docs_response = client.get("/docs")
    assert docs_response.status_code == 200

    openapi_response = client.get("/openapi.json")
    assert openapi_response.status_code == 200
    schema = openapi_response.json()
    assert schema["info"]["title"] == "OnionCare AI API"


def test_app_info_endpoint_and_no_secrets_exposed() -> None:
    """Verify /api/v1/app-info returns public configuration without exposing secrets."""
    from app.config import get_settings

    settings = get_settings()
    response = client.get("/api/v1/app-info")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["app_name"] == settings.APP_NAME
    assert data["api_version"] == settings.APP_VERSION
    assert data["supported_languages"] == ["English", "Marathi", "Hindi"]
    assert "Purple Blotch" in data["supported_disease_categories"]
    assert data["max_upload_size_mb"] == settings.MAX_UPLOAD_SIZE_MB
    assert data["api_docs_path"] == "/docs"

    assert settings.JWT_SECRET_KEY not in response.text
    if settings.DB_PASSWORD:
        assert settings.DB_PASSWORD not in response.text

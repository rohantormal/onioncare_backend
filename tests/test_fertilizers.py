"""Phase 4 Pytest suite for Fertilizer Guide APIs."""

from collections.abc import Generator
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.fertilizer import Fertilizer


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


def test_fertilizer_list_search_filter_and_verification(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify fertilizer listing, search, crop stage filter, and unverified labeling."""
    verified = Fertilizer(
        name="Urea (Nitrogen Source)",
        fertilizer_type="Nitrogenous",
        nutrient_composition="46% N",
        crop_stage="Vegetative",
        dosage="As per state agricultural recommendation",
        dosage_unit="kg/ha",
        application_method="Split top dressing after irrigation.",
        precautions="Avoid application on wet foliage.",
        source_reference="ICAR-DOGR Onion Nutrient Advisory",
        is_verified=True,
    )
    unverified = Fertilizer(
        name="Potassium Sulfate Draft",
        fertilizer_type="Potassic",
        nutrient_composition="50% K2O",
        crop_stage="Bulb Development",
        dosage="Pending label verification",
        dosage_unit="kg/ha",
        application_method="Basal or fertigation pending verification.",
        is_verified=False,
    )
    db_session.add_all([verified, unverified])
    db_session.flush()

    all_resp = client.get("/api/v1/fertilizers")
    assert all_resp.status_code == 200
    all_items = all_resp.json()["data"]["items"]
    assert len(all_items) == 2
    assert all_items[0]["verification_status"] == "verified"
    assert all_items[1]["is_verified"] is False
    assert all_items[1]["verification_status"] == "unverified"

    verified_only = client.get("/api/v1/fertilizers?verified_only=true")
    assert verified_only.status_code == 200
    assert len(verified_only.json()["data"]["items"]) == 1

    stage_resp = client.get("/api/v1/fertilizers?crop_stage=Vegetative")
    assert stage_resp.status_code == 200
    assert len(stage_resp.json()["data"]["items"]) == 1
    assert stage_resp.json()["data"]["items"][0]["name"] == "Urea (Nitrogen Source)"

    search_resp = client.get("/api/v1/fertilizers/search?q=nitrogen")
    assert search_resp.status_code == 200
    assert len(search_resp.json()["data"]["items"]) == 1

    detail_resp = client.get(f"/api/v1/fertilizers/{verified.id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["data"]["source_reference"] == "ICAR-DOGR Onion Nutrient Advisory"

    assert client.get(f"/api/v1/fertilizers/{uuid.uuid4()}").status_code == 404

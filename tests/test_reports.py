"""Phase 7 Pytest suite for Analytics, Reports, ReportLab PDFs, and Admin Analytics."""

from collections.abc import Generator
from datetime import datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.crop_tip import CropTip
from app.models.disease import Disease
from app.models.disease_treatment import DiseaseTreatment
from app.models.farm import Farm
from app.models.recommendation_history import RecommendationHistory
from app.models.scan import Scan
from app.models.scan_result import ScanResult
from app.models.spray_recommendation import SprayRecommendation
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
    preferred_language: str = "Marathi",
) -> dict:
    user = User(
        full_name=f"Farmer {role}",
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
    return login.json()["data"]


def _seed_analytics_dataset(
    db_session: Session,
    user_id: uuid.UUID,
) -> dict:
    healthy = Disease(
        name="Healthy",
        slug="healthy",
        description="Healthy onion leaf.",
        symptoms="Uniform green foliage.",
    )
    purple = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        scientific_name="Alternaria porri",
        description="Fungal foliar blotch.",
        symptoms="Purple sunken lesions on leaves.",
    )
    downy = Disease(
        name="Downy Mildew",
        slug="downy-mildew",
        scientific_name="Peronospora destructor",
        description="Oomycete foliar disease.",
        symptoms="Pale green patches with grayish-violet growth.",
    )
    db_session.add_all([healthy, purple, downy])
    db_session.flush()

    farm = Farm(
        user_id=user_id,
        farm_name="Niphad Onion Plot",
        location="Niphad, Nashik",
        area=3.0,
        area_unit="acre",
        soil_type="Black Soil",
    )
    db_session.add(farm)
    db_session.flush()

    # Scans across UTC month boundary + different outcomes
    s_healthy = Scan(
        user_id=user_id,
        farm_id=farm.id,
        image_path="uploads/h1.jpg",
        image_url="/uploads/h1.jpg",
        status="completed",
        created_at=datetime(2026, 10, 31, 23, 30, tzinfo=timezone.utc),
    )
    s_purple_1 = Scan(
        user_id=user_id,
        farm_id=farm.id,
        image_path="uploads/p1.jpg",
        image_url="/uploads/p1.jpg",
        status="completed",
        created_at=datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc),
    )
    s_purple_2 = Scan(
        user_id=user_id,
        farm_id=farm.id,
        image_path="uploads/p2.jpg",
        image_url="/uploads/p2.jpg",
        status="completed",
        created_at=datetime(2026, 11, 5, 11, 0, tzinfo=timezone.utc),
    )
    s_uncertain = Scan(
        user_id=user_id,
        farm_id=farm.id,
        image_path="uploads/u1.jpg",
        image_url="/uploads/u1.jpg",
        status="completed",
        created_at=datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc),
    )
    s_failed = Scan(
        user_id=user_id,
        farm_id=farm.id,
        image_path="uploads/f1.jpg",
        image_url="/uploads/f1.jpg",
        status="failed",
        created_at=datetime(2026, 11, 7, 9, 0, tzinfo=timezone.utc),
    )
    db_session.add_all([s_healthy, s_purple_1, s_purple_2, s_uncertain, s_failed])
    db_session.flush()

    db_session.add_all(
        [
            ScanResult(
                scan_id=s_healthy.id,
                disease_id=healthy.id,
                confidence_score=0.94,
                prediction_status="completed",
                is_model_prediction=True,
            ),
            ScanResult(
                scan_id=s_purple_1.id,
                disease_id=purple.id,
                confidence_score=0.88,
                prediction_status="completed",
                is_model_prediction=True,
            ),
            ScanResult(
                scan_id=s_purple_2.id,
                disease_id=purple.id,
                confidence_score=0.75,
                prediction_status="mock_prediction",
                is_model_prediction=False,
            ),
            ScanResult(
                scan_id=s_uncertain.id,
                disease_id=downy.id,
                confidence_score=0.41,
                prediction_status="low_confidence",
                is_model_prediction=True,
            ),
        ]
    )
    db_session.flush()

    return {
        "farm": farm,
        "healthy": healthy,
        "purple": purple,
        "downy": downy,
        "s_purple_1": s_purple_1,
        "s_uncertain": s_uncertain,
    }


def test_empty_analytics_and_zero_division_safety(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify analytics endpoints return safe zero counts and no division-by-zero errors when empty."""
    farmer = _create_user_and_login(
        client, db_session, "empty.ana@example.com", "9855000001"
    )
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}

    dash = client.get("/api/v1/analytics/dashboard", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["data"]["total_scans"] == 0
    assert dash.json()["data"]["most_frequently_detected_disease"] is None

    health_dist = client.get("/api/v1/analytics/health-distribution", headers=headers)
    assert health_dist.status_code == 200
    assert health_dist.json()["data"]["total_classified"] == 0
    assert health_dist.json()["data"]["healthy_percentage"] == 0.0

    conf = client.get("/api/v1/analytics/confidence", headers=headers)
    assert conf.status_code == 200
    assert conf.json()["data"]["total_model_predictions"] == 0
    assert conf.json()["data"]["average_confidence"] is None

    # Invalid date range must return 400
    bad_range = client.get(
        "/api/v1/analytics/dashboard?start_date=2026-11-10&end_date=2026-11-01",
        headers=headers,
    )
    assert bad_range.status_code == 400
    assert bad_range.json()["error_code"] == "INVALID_DATE_RANGE"


def test_farmer_analytics_calculations_and_timezone_boundaries(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify dashboard, disease, farm, monthly, weekly, health-distribution, and confidence analytics."""
    farmer = _create_user_and_login(
        client, db_session, "ana.farmer@example.com", "9855000011"
    )
    other = _create_user_and_login(
        client, db_session, "ana.other@example.com", "9855000012"
    )
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    seeded = _seed_analytics_dataset(db_session, uuid.UUID(farmer["user"]["id"]))
    farm = seeded["farm"]

    # Dashboard analytics
    dash = client.get("/api/v1/analytics/dashboard", headers=headers).json()["data"]
    assert dash["total_scans"] == 5
    assert dash["healthy_scans"] == 1
    assert dash["diseased_scans"] == 2
    assert dash["uncertain_scans"] == 1
    assert dash["most_frequently_detected_disease"]["slug"] == "purple-blotch"

    # Disease statistics excludes uncertain Downy Mildew and excludes Healthy from disease counts
    diseases = client.get("/api/v1/analytics/diseases", headers=headers).json()["data"]
    assert diseases["total_valid_predictions"] == 3
    assert len(diseases["diseases"]) == 1
    assert diseases["diseases"][0]["slug"] == "purple-blotch"
    assert diseases["diseases"][0]["total_detections"] == 2
    assert diseases["diseases"][0]["percentage_of_valid_predictions"] == 66.67

    # Health distribution excludes failed scan
    dist = client.get("/api/v1/analytics/health-distribution", headers=headers).json()["data"]
    assert dist["total_classified"] == 4
    assert dist["healthy_count"] == 1
    assert dist["diseased_count"] == 2
    assert dist["uncertain_count"] == 1

    # Confidence analytics uses ONLY is_model_prediction=True (3 predictions: 0.94, 0.88, 0.41)
    conf = client.get("/api/v1/analytics/confidence", headers=headers).json()["data"]
    assert conf["total_model_predictions"] == 3
    assert conf["low_confidence_count"] == 1
    assert conf["min_confidence"] == 0.41
    assert conf["max_confidence"] == 0.94
    assert "certainty" in conf["disclaimer"].lower()

    # Monthly boundary: 2026-10-31T23:30Z stays in 2026-10; Nov scans in 2026-11
    monthly = client.get("/api/v1/analytics/monthly?year=2026", headers=headers).json()["data"]
    by_month = {m["month"]: m for m in monthly}
    assert by_month["2026-10"]["total_scans"] == 1
    assert by_month["2026-10"]["healthy_scans"] == 1
    assert by_month["2026-11"]["total_scans"] == 4

    # Weekly analytics
    weekly = client.get("/api/v1/analytics/weekly", headers=headers).json()["data"]
    assert "UTC" in weekly["week_definition"]
    assert len(weekly["weeks"]) >= 2

    # Farm analytics ownership
    farm_ana = client.get(f"/api/v1/analytics/farms/{farm.id}", headers=headers)
    assert farm_ana.status_code == 200
    assert farm_ana.json()["data"]["total_scans"] == 5
    assert (
        client.get(f"/api/v1/analytics/farms/{farm.id}", headers=other_headers).status_code
        == 404
    )


def test_date_wise_scan_reports_and_recommendation_reports(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify paginated scan reports and verification-safe recommendation reports."""
    farmer = _create_user_and_login(
        client, db_session, "rep.farmer@example.com", "9855000021"
    )
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    user_id = uuid.UUID(farmer["user"]["id"])
    seeded = _seed_analytics_dataset(db_session, user_id)

    # Date filter captures only November scans
    scan_rep = client.get(
        "/api/v1/reports/scans?start_date=2026-11-01&end_date=2026-11-30&page=1&limit=2",
        headers=headers,
    )
    assert scan_rep.status_code == 200
    assert scan_rep.json()["data"]["pagination"]["total"] == 4
    assert len(scan_rep.json()["data"]["items"]) == 2

    # Recommendation history report excludes unverified sprays
    verified_spray = SprayRecommendation(
        disease_id=seeded["purple"].id,
        product_name="Verified Product",
        active_ingredient="Verified Ingredient",
        dosage="Label-based",
        dosage_unit="ml/L",
        application_method="Spray per label.",
        source_reference="CIBRC Approved Label (Fixture)",
        is_verified=True,
        is_active=True,
    )
    unverified_spray = SprayRecommendation(
        disease_id=seeded["purple"].id,
        product_name="Unverified Chemical",
        active_ingredient="Unverified",
        dosage="TBD",
        dosage_unit="ml/L",
        application_method="Unverified.",
        is_verified=False,
        is_active=True,
    )
    db_session.add_all([verified_spray, unverified_spray])
    db_session.flush()

    history = RecommendationHistory(
        user_id=user_id,
        scan_id=seeded["s_purple_1"].id,
        disease_id=seeded["purple"].id,
        recommendation_ids={
            "treatment_ids": [],
            "spray_ids": [str(verified_spray.id), str(unverified_spray.id)],
            "organic_ids": [],
            "tip_ids": [],
        },
        recommendation_status="verified",
        summary_notes="Verified history entry.",
    )
    db_session.add(history)
    db_session.flush()

    rec_rep = client.get("/api/v1/reports/recommendations", headers=headers)
    assert rec_rep.status_code == 200
    items = rec_rep.json()["data"]["items"]
    assert len(items) == 1
    assert len(items[0]["recommendation_details"]["verified_sprays"]) == 1
    assert "Verified Product" in items[0]["recommendation_details"]["verified_sprays"][0]


def test_pdf_generation_marathi_unicode_and_ownership(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify scan PDF & summary PDF generation, Marathi rendering, and user isolation."""
    farmer = _create_user_and_login(
        client, db_session, "pdf.farmer@example.com", "9855000031", preferred_language="Marathi"
    )
    other = _create_user_and_login(
        client, db_session, "pdf.other@example.com", "9855000032"
    )
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    seeded = _seed_analytics_dataset(db_session, uuid.UUID(farmer["user"]["id"]))

    db_session.add_all(
        [
            DiseaseTreatment(
                disease_id=seeded["purple"].id,
                treatment_overview="कांदा करपा रोगासाठी स्वच्छता व निचरा व्यवस्थापन.",
                source_reference="ICAR-DOGR Advisory Fixture",
                is_verified=True,
                is_active=True,
            ),
            CropTip(
                title="पाण्याचा निचरा",
                description="कांद्याच्या शेतात पाणी साचू देऊ नका.",
                category="Irrigation",
                language="Marathi",
                source_reference="MPKV Guide Fixture",
                is_verified=True,
                is_active=True,
            ),
        ]
    )
    db_session.flush()

    # Confident scan PDF
    pdf_resp = client.get(
        f"/api/v1/reports/scans/{seeded['s_purple_1'].id}/pdf", headers=headers
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # Uncertain scan PDF also succeeds safely
    uncertain_pdf = client.get(
        f"/api/v1/reports/scans/{seeded['s_uncertain'].id}/pdf", headers=headers
    )
    assert uncertain_pdf.status_code == 200
    assert uncertain_pdf.content.startswith(b"%PDF-")

    # Unauthorized user cannot download another user's scan PDF
    assert (
        client.get(
            f"/api/v1/reports/scans/{seeded['s_purple_1'].id}/pdf", headers=other_headers
        ).status_code
        == 404
    )

    # Summary PDF
    summary_pdf = client.get("/api/v1/reports/summary/pdf", headers=headers)
    assert summary_pdf.status_code == 200
    assert summary_pdf.headers["content-type"] == "application/pdf"
    assert summary_pdf.content.startswith(b"%PDF-")


def test_admin_analytics_authorization_and_results(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify admin analytics require admin role and return platform aggregates."""
    farmer = _create_user_and_login(
        client, db_session, "adm.farmer@example.com", "9855000041", role="farmer"
    )
    admin = _create_user_and_login(
        client, db_session, "adm.admin@example.com", "9855000042", role="admin"
    )
    _seed_analytics_dataset(db_session, uuid.UUID(farmer["user"]["id"]))

    farmer_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    for endpoint in [
        "/api/v1/admin/analytics/dashboard",
        "/api/v1/admin/analytics/diseases",
        "/api/v1/admin/analytics/users",
    ]:
        assert client.get(endpoint).status_code == 401
        assert client.get(endpoint, headers=farmer_headers).status_code == 403
        assert client.get(endpoint, headers=admin_headers).status_code == 200

    dash = client.get(
        "/api/v1/admin/analytics/dashboard", headers=admin_headers
    ).json()["data"]
    assert dash["total_registered_users"] == 2
    assert dash["total_farms"] == 1
    assert dash["total_scans"] == 5
    assert dash["total_completed_scans"] == 4
    assert dash["total_failed_scans"] == 1

    users_data = client.get(
        "/api/v1/admin/analytics/users", headers=admin_headers
    ).json()["data"]
    assert users_data["total_users"] == 2
    assert users_data["admin_users"] == 1
    assert users_data["farmer_users"] == 1

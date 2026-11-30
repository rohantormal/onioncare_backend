"""Phase 6 Pytest suite for treatments, sprays, fertilizers, recommendations, and admin RBAC."""

from collections.abc import Generator
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models.crop_tip import CropTip
from app.models.disease import Disease
from app.models.disease_treatment import DiseaseTreatment
from app.models.farm import Farm
from app.models.fertilizer import Fertilizer
from app.models.fertilizer_recommendation import FertilizerRecommendation
from app.models.organic_treatment import OrganicTreatment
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
        full_name=f"Test {role.title()}",
        email=email,
        mobile_number=mobile,
        hashed_password=hash_password(PASSWORD),
        preferred_language=preferred_language,
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": PASSWORD},
    )
    assert login_resp.status_code == 200
    return login_resp.json()["data"]


def _seed_diseases(db_session: Session) -> tuple[Disease, Disease]:
    healthy = Disease(
        name="Healthy",
        slug="healthy",
        description="Healthy onion crop classification.",
        symptoms="Uniform green foliage.",
        is_active=True,
    )
    purple = Disease(
        name="Purple Blotch",
        slug="purple-blotch",
        scientific_name="Alternaria porri",
        description="Fungal foliar disease of onion.",
        symptoms="Water-soaked spots turning purplish.",
        is_active=True,
    )
    db_session.add_all([healthy, purple])
    db_session.flush()
    return healthy, purple


def test_disease_treatments_listing_masking_and_healthy_handling(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify unverified chemical info is masked publicly and Healthy gets preventive notice."""
    healthy, purple = _seed_diseases(db_session)

    verified_t = DiseaseTreatment(
        disease_id=purple.id,
        treatment_overview="Verified cultural and sanitation management fixture.",
        cultural_management="Maintain proper spacing and drainage.",
        chemical_treatment_info="Verified label-only reference placeholder.",
        source_reference="ICAR-DOGR Onion Pathology Reference (Test Fixture)",
        is_verified=True,
        is_active=True,
    )
    unverified_t = DiseaseTreatment(
        disease_id=purple.id,
        treatment_overview="Unverified draft treatment entry.",
        chemical_treatment_info="UNVERIFIED_CHEMICAL_MUST_NOT_APPEAR",
        is_verified=False,
        is_active=True,
    )
    db_session.add_all([verified_t, unverified_t])
    db_session.flush()

    list_resp = client.get("/api/v1/treatments/diseases")
    assert list_resp.status_code == 200
    items = list_resp.json()["data"]["items"]
    assert len(items) == 2
    by_id = {item["id"]: item for item in items}
    assert by_id[str(verified_t.id)]["chemical_treatment_info"] is not None
    assert by_id[str(unverified_t.id)]["chemical_treatment_info"] is None
    assert by_id[str(unverified_t.id)]["verification_status"] == "not_verified"

    detail_resp = client.get(f"/api/v1/treatments/diseases/{purple.id}")
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["data"]["items"]) == 2

    healthy_resp = client.get(f"/api/v1/treatments/diseases/{healthy.id}")
    assert healthy_resp.status_code == 200
    assert healthy_resp.json()["data"]["items"] == []
    assert "preventive" in healthy_resp.json()["message"].lower()

    assert client.get("/api/v1/treatments/diseases/invalid-uuid").status_code == 422
    assert client.get(f"/api/v1/treatments/diseases/{uuid.uuid4()}").status_code == 404


def test_spray_recommendations_filter_unverified_entries(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify unverified spray entries are never returned as verified recommendations."""
    healthy, purple = _seed_diseases(db_session)

    unverified_spray = SprayRecommendation(
        disease_id=purple.id,
        product_name="Draft Unverified Product",
        active_ingredient="Pending Verification",
        dosage="TBD",
        dosage_unit="ml/L",
        application_method="Pending label verification.",
        is_verified=False,
        is_active=True,
    )
    db_session.add(unverified_spray)
    db_session.flush()

    # Public list must exclude unverified sprays
    list_resp = client.get("/api/v1/recommendations/sprays")
    assert list_resp.status_code == 200
    assert list_resp.json()["data"]["items"] == []

    # Disease spray endpoint must return recommendation_status='not_verified'
    bundle_resp = client.get(f"/api/v1/recommendations/sprays/{purple.id}")
    assert bundle_resp.status_code == 200
    assert bundle_resp.json()["data"]["recommendation_status"] == "not_verified"
    assert bundle_resp.json()["data"]["items"] == []

    # Now add a verified spray with source reference
    verified_spray = SprayRecommendation(
        disease_id=purple.id,
        product_name="Label-Verified Test Entry",
        active_ingredient="Verified Reference Ingredient",
        dosage="Label-specified",
        dosage_unit="as per label",
        application_method="Foliar spray per approved label directions.",
        precautions="Use PPE; avoid drift near water bodies.",
        source_reference="CIBRC Approved Label Reference (Test Fixture)",
        is_verified=True,
        is_active=True,
    )
    db_session.add(verified_spray)
    db_session.flush()

    verified_list = client.get("/api/v1/recommendations/sprays")
    assert len(verified_list.json()["data"]["items"]) == 1
    assert verified_list.json()["data"]["items"][0]["recommendation_status"] == "verified"

    verified_bundle = client.get(f"/api/v1/recommendations/sprays/{purple.id}")
    assert verified_bundle.json()["data"]["recommendation_status"] == "verified"
    assert len(verified_bundle.json()["data"]["items"]) == 1

    # Healthy classification must never return disease sprays
    healthy_bundle = client.get(f"/api/v1/recommendations/sprays/{healthy.id}")
    assert healthy_bundle.json()["data"]["recommendation_status"] == "not_verified"
    assert healthy_bundle.json()["data"]["items"] == []


def test_context_fertilizer_and_organic_treatments(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify context-aware fertilizer guidance and organic treatment APIs."""
    farmer = _create_user_and_login(
        client, db_session, "fert.farmer@example.com", "9844000001"
    )
    headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    _, purple = _seed_diseases(db_session)

    farm = Farm(
        user_id=farmer["user"]["id"],
        farm_name="Nashik Black Soil Farm",
        district="Nashik",
        soil_type="Black Soil",
        area=2.0,
        area_unit="acre",
    )
    fert = Fertilizer(
        name="Basal Nutrient Fixture",
        fertilizer_type="Complex",
        nutrient_composition="Verified Fixture NPK",
        crop_stage="Basal",
        dosage="Soil-test based",
        dosage_unit="kg/ha",
        application_method="Soil incorporation at planting.",
        source_reference="ICAR-DOGR Nutrient Advisory (Test Fixture)",
        is_verified=True,
        is_active=True,
    )
    db_session.add_all([farm, fert])
    db_session.flush()

    fert_rec = FertilizerRecommendation(
        fertilizer_id=fert.id,
        crop_stage="Basal",
        soil_type="Black Soil",
        guidance_notes="Apply basal nutrients based on soil test report.",
        dosage_guidance="Follow soil-test schedule",
        source_reference="ICAR-DOGR Nutrient Advisory (Test Fixture)",
        is_verified=True,
        is_active=True,
    )
    organic = OrganicTreatment(
        disease_id=purple.id,
        title="Remove Infected Onion Leaf Debris",
        category="Field Sanitation",
        description="Collect and destroy severely infected leaves to reduce inoculum.",
        source_reference="ICAR-DOGR IPM Guide (Test Fixture)",
        is_verified=True,
        is_active=True,
    )
    db_session.add_all([fert_rec, organic])
    db_session.flush()

    # Insufficient context returns explicit missing_context explanation
    insufficient = client.get("/api/v1/recommendations/fertilizers", headers=headers)
    assert insufficient.status_code == 200
    assert insufficient.json()["data"]["recommendation_status"] == "insufficient_context"
    assert len(insufficient.json()["data"]["missing_context"]) >= 2

    # Sufficient context using owned farm + crop_stage returns verified guidance
    matched = client.get(
        f"/api/v1/recommendations/fertilizers?crop_stage=Basal&farm_id={farm.id}&soil_test_available=true",
        headers=headers,
    )
    assert matched.status_code == 200
    assert matched.json()["data"]["recommendation_status"] == "verified"
    assert len(matched.json()["data"]["items"]) == 1

    # Organic treatments listing and disease filtering
    org_list = client.get("/api/v1/treatments/organic?category=Field Sanitation")
    assert org_list.status_code == 200
    assert len(org_list.json()["data"]["items"]) == 1

    org_disease = client.get(f"/api/v1/treatments/organic/{purple.id}")
    assert org_disease.status_code == 200
    assert len(org_disease.json()["data"]["items"]) == 1


def test_scan_based_recommendations_low_confidence_and_history_isolation(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify scan recommendation matching, low-confidence suppression, and history isolation."""
    farmer_a = _create_user_and_login(
        client, db_session, "rec.a@example.com", "9844000011", preferred_language="Marathi"
    )
    farmer_b = _create_user_and_login(
        client, db_session, "rec.b@example.com", "9844000012", preferred_language="English"
    )
    headers_a = {"Authorization": f"Bearer {farmer_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {farmer_b['access_token']}"}

    healthy, purple = _seed_diseases(db_session)

    db_session.add_all(
        [
            DiseaseTreatment(
                disease_id=purple.id,
                treatment_overview="Verified Purple Blotch IPM fixture.",
                chemical_treatment_info="Verified label guidance.",
                source_reference="ICAR-DOGR IPM Fixture",
                is_verified=True,
                is_active=True,
            ),
            SprayRecommendation(
                disease_id=purple.id,
                product_name="Verified Test Fungicide",
                active_ingredient="Test Active",
                dosage="Label-specified",
                dosage_unit="g/L",
                application_method="Spray evenly per label.",
                source_reference="CIBRC Label Fixture",
                is_verified=True,
                is_active=True,
            ),
            CropTip(
                title="निचरा व्यवस्थापन",
                description="शेतात पाणी साचू देऊ नका.",
                category="Irrigation",
                language="Marathi",
                source_reference="MPKV Advisory Fixture",
                is_verified=True,
                is_active=True,
            ),
        ]
    )

    confident_scan = Scan(
        user_id=farmer_a["user"]["id"],
        image_path="uploads/confident.jpg",
        image_url="/uploads/confident.jpg",
        status="completed",
    )
    uncertain_scan = Scan(
        user_id=farmer_a["user"]["id"],
        image_path="uploads/uncertain.jpg",
        image_url="/uploads/uncertain.jpg",
        status="completed",
    )
    healthy_scan = Scan(
        user_id=farmer_a["user"]["id"],
        image_path="uploads/healthy.jpg",
        image_url="/uploads/healthy.jpg",
        status="completed",
    )
    db_session.add_all([confident_scan, uncertain_scan, healthy_scan])
    db_session.flush()

    db_session.add_all(
        [
            ScanResult(
                scan_id=confident_scan.id,
                disease_id=purple.id,
                confidence_score=0.91,
                prediction_status="completed",
                is_model_prediction=True,
            ),
            ScanResult(
                scan_id=uncertain_scan.id,
                disease_id=purple.id,
                confidence_score=0.38,
                prediction_status="low_confidence",
                is_model_prediction=True,
            ),
            ScanResult(
                scan_id=healthy_scan.id,
                disease_id=healthy.id,
                confidence_score=0.95,
                prediction_status="completed",
                is_model_prediction=True,
            ),
        ]
    )
    db_session.flush()

    # 1. Confident disease scan returns verified recommendations + saves history
    rec_resp = client.get(
        f"/api/v1/scans/{confident_scan.id}/recommendations", headers=headers_a
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()["data"]
    assert rec_data["recommendation_status"] == "verified"
    assert len(rec_data["treatment"]) == 1
    assert len(rec_data["spray_recommendations"]) == 1
    assert len(rec_data["preventive_tips"]) == 1
    assert rec_data["preventive_tips"][0]["language"] == "Marathi"

    # Calling again must NOT create duplicate RecommendationHistory rows
    assert (
        client.get(
            f"/api/v1/scans/{confident_scan.id}/recommendations", headers=headers_a
        ).status_code
        == 200
    )

    # 2. Low-confidence scan must NOT return chemical treatments or sprays
    low_resp = client.get(
        f"/api/v1/scans/{uncertain_scan.id}/recommendations", headers=headers_a
    )
    assert low_resp.status_code == 200
    low_data = low_resp.json()["data"]
    assert low_data["recommendation_status"] == "uncertain_scan"
    assert low_data["treatment"] == []
    assert low_data["spray_recommendations"] == []

    # 3. Healthy scan returns preventive_only without disease sprays
    healthy_resp = client.get(
        f"/api/v1/scans/{healthy_scan.id}/recommendations", headers=headers_a
    )
    assert healthy_resp.status_code == 200
    assert healthy_resp.json()["data"]["recommendation_status"] == "preventive_only"
    assert healthy_resp.json()["data"]["spray_recommendations"] == []

    # 4. Farmer B cannot access Farmer A's scan recommendations or history
    assert (
        client.get(
            f"/api/v1/scans/{confident_scan.id}/recommendations", headers=headers_b
        ).status_code
        == 404
    )
    hist_a = client.get("/api/v1/recommendations/history", headers=headers_a)
    hist_b = client.get("/api/v1/recommendations/history", headers=headers_b)
    assert hist_a.status_code == 200
    assert hist_a.json()["data"]["pagination"]["total"] == 3
    assert hist_b.json()["data"]["pagination"]["total"] == 0


def test_admin_authorization_and_source_verification_enforcement(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify only admins can manage recommendations and verification requires source_reference."""
    farmer = _create_user_and_login(
        client, db_session, "plain.farmer@example.com", "9844000021", role="farmer"
    )
    admin = _create_user_and_login(
        client, db_session, "admin.user@example.com", "9844000022", role="admin"
    )
    _, purple = _seed_diseases(db_session)

    farmer_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    payload = {
        "disease_id": str(purple.id),
        "treatment_overview": "Admin managed onion treatment overview.",
        "is_verified": False,
    }

    # Unauthenticated -> 401; Farmer -> 403
    assert client.post("/api/v1/admin/treatments/diseases", json=payload).status_code == 401
    assert (
        client.post(
            "/api/v1/admin/treatments/diseases", json=payload, headers=farmer_headers
        ).status_code
        == 403
    )

    # Admin creates unverified treatment -> 201
    create_resp = client.post(
        "/api/v1/admin/treatments/diseases", json=payload, headers=admin_headers
    )
    assert create_resp.status_code == 201
    treatment_id = create_resp.json()["data"]["id"]

    # Trying to verify without source_reference must fail with 400
    bad_verify = client.patch(
        f"/api/v1/admin/treatments/diseases/{treatment_id}/verify",
        json={"is_verified": True},
        headers=admin_headers,
    )
    assert bad_verify.status_code == 400
    assert bad_verify.json()["error_code"] == "SOURCE_REFERENCE_REQUIRED"

    # Verifying with source_reference succeeds
    ok_verify = client.patch(
        f"/api/v1/admin/treatments/diseases/{treatment_id}/verify",
        json={
            "is_verified": True,
            "source_reference": "ICAR-DOGR Verified Publication (Test)",
        },
        headers=admin_headers,
    )
    assert ok_verify.status_code == 200
    assert ok_verify.json()["data"]["is_verified"] is True

    # Admin can create and toggle crop tips
    tip_resp = client.post(
        "/api/v1/admin/crop-tips",
        json={
            "title": "Admin Verified Tip",
            "description": "Use well-drained raised beds for onion nursery.",
            "category": "Soil preparation",
            "language": "English",
            "source_reference": "MPKV Onion Guide",
            "is_verified": True,
        },
        headers=admin_headers,
    )
    assert tip_resp.status_code == 201
    assert tip_resp.json()["data"]["verification_status"] == "verified"


def test_phase6_database_constraints(db_session: Session) -> None:
    """Verify PostgreSQL check constraints on User.role and RecommendationHistory."""
    invalid_role_user = User(
        full_name="Invalid Role",
        email="badrole@example.com",
        hashed_password=hash_password(PASSWORD),
        role="superuser",
    )
    db_session.add(invalid_role_user)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    user = User(
        full_name="Constraint User",
        email="constraint.u@example.com",
        hashed_password=hash_password(PASSWORD),
        role="farmer",
    )
    db_session.add(user)
    db_session.flush()

    scan = Scan(
        user_id=user.id,
        image_path="uploads/c.jpg",
        image_url="/uploads/c.jpg",
        status="completed",
    )
    db_session.add(scan)
    db_session.flush()

    bad_history = RecommendationHistory(
        user_id=user.id,
        scan_id=scan.id,
        recommendation_ids={},
        recommendation_status="invalid_status",
    )
    db_session.add(bad_history)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

"""Admin-protected FastAPI routes for managing agricultural recommendations."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.auth_schema import MessageResponse
from app.schemas.crop_tip_schema import (
    CropTipApiResponse,
    CropTipCreate,
    CropTipResponse,
    CropTipUpdate,
)
from app.schemas.fertilizer_schema import (
    FertilizerApiResponse,
    FertilizerCreate,
    FertilizerRecommendationApiResponse,
    FertilizerRecommendationCreate,
    FertilizerRecommendationUpdate,
    FertilizerUpdate,
)
from app.schemas.organic_treatment_schema import (
    OrganicTreatmentApiResponse,
    OrganicTreatmentCreate,
    OrganicTreatmentUpdate,
)
from app.schemas.recommendation_schema import (
    AdminActiveStatusUpdate,
    AdminVerificationUpdate,
)
from app.schemas.spray_schema import (
    SprayRecommendationApiResponse,
    SprayRecommendationCreate,
    SprayRecommendationUpdate,
)
from app.schemas.treatment_schema import (
    DiseaseTreatmentApiResponse,
    DiseaseTreatmentCreate,
    DiseaseTreatmentUpdate,
)
from app.schemas.user_schema import ErrorResponse
from app.services import (
    crop_tip_service,
    fertilizer_service,
    organic_treatment_service,
    spray_service,
    treatment_service,
)
from app.utils.dependencies import require_roles


router = APIRouter(
    prefix="/admin",
    tags=["Admin Recommendations"],
    dependencies=[Depends(require_roles("admin"))],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Admin role required"},
        404: {"model": ErrorResponse, "description": "Resource not found"},
    },
)


# ----------------------------------------------------------------------
# Disease Treatments Admin CRUD
# ----------------------------------------------------------------------


@router.post(
    "/treatments/diseases",
    response_model=DiseaseTreatmentApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create disease treatment",
)
def admin_create_disease_treatment(
    payload: DiseaseTreatmentCreate,
    db: Session = Depends(get_db),
) -> DiseaseTreatmentApiResponse:
    record = treatment_service.create_disease_treatment(db=db, payload=payload)
    return DiseaseTreatmentApiResponse(
        success=True,
        message="Disease treatment created successfully",
        data=treatment_service.serialize_treatment(record, mask_unverified_chemical=False),
    )


@router.put(
    "/treatments/diseases/{treatment_id}",
    response_model=DiseaseTreatmentApiResponse,
    summary="Admin: Update disease treatment",
)
def admin_update_disease_treatment(
    treatment_id: uuid.UUID,
    payload: DiseaseTreatmentUpdate,
    db: Session = Depends(get_db),
) -> DiseaseTreatmentApiResponse:
    record = treatment_service.update_disease_treatment(
        db=db, treatment_id=treatment_id, payload=payload
    )
    return DiseaseTreatmentApiResponse(
        success=True,
        message="Disease treatment updated successfully",
        data=treatment_service.serialize_treatment(record, mask_unverified_chemical=False),
    )


@router.patch(
    "/treatments/diseases/{treatment_id}/verify",
    response_model=DiseaseTreatmentApiResponse,
    summary="Admin: Verify or unverify disease treatment",
)
def admin_verify_disease_treatment(
    treatment_id: uuid.UUID,
    payload: AdminVerificationUpdate,
    db: Session = Depends(get_db),
) -> DiseaseTreatmentApiResponse:
    record = treatment_service.set_treatment_verification(
        db=db,
        treatment_id=treatment_id,
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
    )
    return DiseaseTreatmentApiResponse(
        success=True,
        message="Disease treatment verification updated",
        data=treatment_service.serialize_treatment(record, mask_unverified_chemical=False),
    )


@router.patch(
    "/treatments/diseases/{treatment_id}/status",
    response_model=DiseaseTreatmentApiResponse,
    summary="Admin: Activate or deactivate disease treatment",
)
def admin_toggle_disease_treatment_status(
    treatment_id: uuid.UUID,
    payload: AdminActiveStatusUpdate,
    db: Session = Depends(get_db),
) -> DiseaseTreatmentApiResponse:
    record = treatment_service.set_treatment_active(
        db=db, treatment_id=treatment_id, is_active=payload.is_active
    )
    return DiseaseTreatmentApiResponse(
        success=True,
        message="Disease treatment active status updated",
        data=treatment_service.serialize_treatment(record, mask_unverified_chemical=False),
    )


@router.delete(
    "/treatments/diseases/{treatment_id}",
    response_model=MessageResponse,
    summary="Admin: Delete disease treatment",
)
def admin_delete_disease_treatment(
    treatment_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> MessageResponse:
    treatment_service.delete_disease_treatment(db=db, treatment_id=treatment_id)
    return MessageResponse(success=True, message="Disease treatment deleted successfully")


# ----------------------------------------------------------------------
# Spray Recommendations Admin CRUD
# ----------------------------------------------------------------------


@router.post(
    "/recommendations/sprays",
    response_model=SprayRecommendationApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create spray recommendation",
)
def admin_create_spray(
    payload: SprayRecommendationCreate,
    db: Session = Depends(get_db),
) -> SprayRecommendationApiResponse:
    record = spray_service.create_spray(db=db, payload=payload)
    return SprayRecommendationApiResponse(
        success=True,
        message="Spray recommendation created successfully",
        data=spray_service.serialize_spray(record),
    )


@router.put(
    "/recommendations/sprays/{spray_id}",
    response_model=SprayRecommendationApiResponse,
    summary="Admin: Update spray recommendation",
)
def admin_update_spray(
    spray_id: uuid.UUID,
    payload: SprayRecommendationUpdate,
    db: Session = Depends(get_db),
) -> SprayRecommendationApiResponse:
    record = spray_service.update_spray(db=db, spray_id=spray_id, payload=payload)
    return SprayRecommendationApiResponse(
        success=True,
        message="Spray recommendation updated successfully",
        data=spray_service.serialize_spray(record),
    )


@router.patch(
    "/recommendations/sprays/{spray_id}/verify",
    response_model=SprayRecommendationApiResponse,
    summary="Admin: Verify or unverify spray recommendation",
)
def admin_verify_spray(
    spray_id: uuid.UUID,
    payload: AdminVerificationUpdate,
    db: Session = Depends(get_db),
) -> SprayRecommendationApiResponse:
    record = spray_service.set_spray_verification(
        db=db,
        spray_id=spray_id,
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
    )
    return SprayRecommendationApiResponse(
        success=True,
        message="Spray recommendation verification updated",
        data=spray_service.serialize_spray(record),
    )


@router.patch(
    "/recommendations/sprays/{spray_id}/status",
    response_model=SprayRecommendationApiResponse,
    summary="Admin: Activate or deactivate spray recommendation",
)
def admin_toggle_spray_status(
    spray_id: uuid.UUID,
    payload: AdminActiveStatusUpdate,
    db: Session = Depends(get_db),
) -> SprayRecommendationApiResponse:
    record = spray_service.set_spray_active(
        db=db, spray_id=spray_id, is_active=payload.is_active
    )
    return SprayRecommendationApiResponse(
        success=True,
        message="Spray recommendation active status updated",
        data=spray_service.serialize_spray(record),
    )


@router.delete(
    "/recommendations/sprays/{spray_id}",
    response_model=MessageResponse,
    summary="Admin: Delete spray recommendation",
)
def admin_delete_spray(
    spray_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> MessageResponse:
    spray_service.delete_spray(db=db, spray_id=spray_id)
    return MessageResponse(success=True, message="Spray recommendation deleted successfully")


# ----------------------------------------------------------------------
# Fertilizers & Fertilizer Recommendations Admin CRUD
# ----------------------------------------------------------------------


@router.post(
    "/fertilizers",
    response_model=FertilizerApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create fertilizer entry",
)
def admin_create_fertilizer(
    payload: FertilizerCreate,
    db: Session = Depends(get_db),
) -> FertilizerApiResponse:
    from app.schemas.fertilizer_schema import FertilizerResponse

    record = fertilizer_service.create_fertilizer(db=db, payload=payload)
    return FertilizerApiResponse(
        success=True,
        message="Fertilizer created successfully",
        data=FertilizerResponse.model_validate(record),
    )


@router.put(
    "/fertilizers/{fertilizer_id}",
    response_model=FertilizerApiResponse,
    summary="Admin: Update fertilizer entry",
)
def admin_update_fertilizer(
    fertilizer_id: uuid.UUID,
    payload: FertilizerUpdate,
    db: Session = Depends(get_db),
) -> FertilizerApiResponse:
    from app.schemas.fertilizer_schema import FertilizerResponse

    record = fertilizer_service.update_fertilizer(
        db=db, fertilizer_id=fertilizer_id, payload=payload
    )
    return FertilizerApiResponse(
        success=True,
        message="Fertilizer updated successfully",
        data=FertilizerResponse.model_validate(record),
    )


@router.patch(
    "/fertilizers/{fertilizer_id}/verify",
    response_model=FertilizerApiResponse,
    summary="Admin: Verify or unverify fertilizer entry",
)
def admin_verify_fertilizer(
    fertilizer_id: uuid.UUID,
    payload: AdminVerificationUpdate,
    db: Session = Depends(get_db),
) -> FertilizerApiResponse:
    from app.schemas.fertilizer_schema import FertilizerResponse

    record = fertilizer_service.set_fertilizer_verification(
        db=db,
        fertilizer_id=fertilizer_id,
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
    )
    return FertilizerApiResponse(
        success=True,
        message="Fertilizer verification updated",
        data=FertilizerResponse.model_validate(record),
    )


@router.patch(
    "/fertilizers/{fertilizer_id}/status",
    response_model=FertilizerApiResponse,
    summary="Admin: Activate or deactivate fertilizer entry",
)
def admin_toggle_fertilizer_status(
    fertilizer_id: uuid.UUID,
    payload: AdminActiveStatusUpdate,
    db: Session = Depends(get_db),
) -> FertilizerApiResponse:
    from app.schemas.fertilizer_schema import FertilizerResponse

    record = fertilizer_service.set_fertilizer_active(
        db=db, fertilizer_id=fertilizer_id, is_active=payload.is_active
    )
    return FertilizerApiResponse(
        success=True,
        message="Fertilizer active status updated",
        data=FertilizerResponse.model_validate(record),
    )


@router.delete(
    "/fertilizers/{fertilizer_id}",
    response_model=MessageResponse,
    summary="Admin: Delete fertilizer entry",
)
def admin_delete_fertilizer(
    fertilizer_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> MessageResponse:
    fertilizer_service.delete_fertilizer(db=db, fertilizer_id=fertilizer_id)
    return MessageResponse(success=True, message="Fertilizer deleted successfully")


@router.post(
    "/recommendations/fertilizers",
    response_model=FertilizerRecommendationApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create context-aware fertilizer recommendation",
)
def admin_create_fertilizer_recommendation(
    payload: FertilizerRecommendationCreate,
    db: Session = Depends(get_db),
) -> FertilizerRecommendationApiResponse:
    record = fertilizer_service.create_fertilizer_recommendation(db=db, payload=payload)
    return FertilizerRecommendationApiResponse(
        success=True,
        message="Fertilizer recommendation created successfully",
        data=fertilizer_service.serialize_fertilizer_recommendation(record),
    )


@router.put(
    "/recommendations/fertilizers/{recommendation_id}",
    response_model=FertilizerRecommendationApiResponse,
    summary="Admin: Update fertilizer recommendation",
)
def admin_update_fertilizer_recommendation(
    recommendation_id: uuid.UUID,
    payload: FertilizerRecommendationUpdate,
    db: Session = Depends(get_db),
) -> FertilizerRecommendationApiResponse:
    record = fertilizer_service.update_fertilizer_recommendation(
        db=db, recommendation_id=recommendation_id, payload=payload
    )
    return FertilizerRecommendationApiResponse(
        success=True,
        message="Fertilizer recommendation updated successfully",
        data=fertilizer_service.serialize_fertilizer_recommendation(record),
    )


@router.delete(
    "/recommendations/fertilizers/{recommendation_id}",
    response_model=MessageResponse,
    summary="Admin: Delete fertilizer recommendation",
)
def admin_delete_fertilizer_recommendation(
    recommendation_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> MessageResponse:
    fertilizer_service.delete_fertilizer_recommendation(
        db=db, recommendation_id=recommendation_id
    )
    return MessageResponse(
        success=True, message="Fertilizer recommendation deleted successfully"
    )


# ----------------------------------------------------------------------
# Organic Treatments Admin CRUD
# ----------------------------------------------------------------------


@router.post(
    "/treatments/organic",
    response_model=OrganicTreatmentApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create organic or cultural treatment",
)
def admin_create_organic_treatment(
    payload: OrganicTreatmentCreate,
    db: Session = Depends(get_db),
) -> OrganicTreatmentApiResponse:
    record = organic_treatment_service.create_organic_treatment(db=db, payload=payload)
    return OrganicTreatmentApiResponse(
        success=True,
        message="Organic treatment created successfully",
        data=organic_treatment_service.serialize_organic(record),
    )


@router.put(
    "/treatments/organic/{treatment_id}",
    response_model=OrganicTreatmentApiResponse,
    summary="Admin: Update organic or cultural treatment",
)
def admin_update_organic_treatment(
    treatment_id: uuid.UUID,
    payload: OrganicTreatmentUpdate,
    db: Session = Depends(get_db),
) -> OrganicTreatmentApiResponse:
    record = organic_treatment_service.update_organic_treatment(
        db=db, treatment_id=treatment_id, payload=payload
    )
    return OrganicTreatmentApiResponse(
        success=True,
        message="Organic treatment updated successfully",
        data=organic_treatment_service.serialize_organic(record),
    )


@router.patch(
    "/treatments/organic/{treatment_id}/verify",
    response_model=OrganicTreatmentApiResponse,
    summary="Admin: Verify or unverify organic treatment",
)
def admin_verify_organic_treatment(
    treatment_id: uuid.UUID,
    payload: AdminVerificationUpdate,
    db: Session = Depends(get_db),
) -> OrganicTreatmentApiResponse:
    record = organic_treatment_service.set_organic_verification(
        db=db,
        treatment_id=treatment_id,
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
    )
    return OrganicTreatmentApiResponse(
        success=True,
        message="Organic treatment verification updated",
        data=organic_treatment_service.serialize_organic(record),
    )


@router.patch(
    "/treatments/organic/{treatment_id}/status",
    response_model=OrganicTreatmentApiResponse,
    summary="Admin: Activate or deactivate organic treatment",
)
def admin_toggle_organic_treatment_status(
    treatment_id: uuid.UUID,
    payload: AdminActiveStatusUpdate,
    db: Session = Depends(get_db),
) -> OrganicTreatmentApiResponse:
    record = organic_treatment_service.set_organic_active(
        db=db, treatment_id=treatment_id, is_active=payload.is_active
    )
    return OrganicTreatmentApiResponse(
        success=True,
        message="Organic treatment active status updated",
        data=organic_treatment_service.serialize_organic(record),
    )


@router.delete(
    "/treatments/organic/{treatment_id}",
    response_model=MessageResponse,
    summary="Admin: Delete organic treatment",
)
def admin_delete_organic_treatment(
    treatment_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> MessageResponse:
    organic_treatment_service.delete_organic_treatment(db=db, treatment_id=treatment_id)
    return MessageResponse(success=True, message="Organic treatment deleted successfully")


# ----------------------------------------------------------------------
# Crop Tips Admin CRUD
# ----------------------------------------------------------------------


@router.post(
    "/crop-tips",
    response_model=CropTipApiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create crop tip",
)
def admin_create_crop_tip(
    payload: CropTipCreate,
    db: Session = Depends(get_db),
) -> CropTipApiResponse:
    record = crop_tip_service.create_crop_tip(db=db, payload=payload)
    return CropTipApiResponse(
        success=True,
        message="Crop tip created successfully",
        data=CropTipResponse.model_validate(record),
    )


@router.put(
    "/crop-tips/{tip_id}",
    response_model=CropTipApiResponse,
    summary="Admin: Update crop tip",
)
def admin_update_crop_tip(
    tip_id: uuid.UUID,
    payload: CropTipUpdate,
    db: Session = Depends(get_db),
) -> CropTipApiResponse:
    record = crop_tip_service.update_crop_tip(db=db, tip_id=tip_id, payload=payload)
    return CropTipApiResponse(
        success=True,
        message="Crop tip updated successfully",
        data=CropTipResponse.model_validate(record),
    )


@router.patch(
    "/crop-tips/{tip_id}/verify",
    response_model=CropTipApiResponse,
    summary="Admin: Verify or unverify crop tip",
)
def admin_verify_crop_tip(
    tip_id: uuid.UUID,
    payload: AdminVerificationUpdate,
    db: Session = Depends(get_db),
) -> CropTipApiResponse:
    record = crop_tip_service.set_crop_tip_verification(
        db=db,
        tip_id=tip_id,
        is_verified=payload.is_verified,
        source_reference=payload.source_reference,
    )
    return CropTipApiResponse(
        success=True,
        message="Crop tip verification updated",
        data=CropTipResponse.model_validate(record),
    )


@router.patch(
    "/crop-tips/{tip_id}/status",
    response_model=CropTipApiResponse,
    summary="Admin: Activate or deactivate crop tip",
)
def admin_toggle_crop_tip_status(
    tip_id: uuid.UUID,
    payload: AdminActiveStatusUpdate,
    db: Session = Depends(get_db),
) -> CropTipApiResponse:
    record = crop_tip_service.set_crop_tip_active(
        db=db, tip_id=tip_id, is_active=payload.is_active
    )
    return CropTipApiResponse(
        success=True,
        message="Crop tip active status updated",
        data=CropTipResponse.model_validate(record),
    )


@router.delete(
    "/crop-tips/{tip_id}",
    response_model=MessageResponse,
    summary="Admin: Delete crop tip",
)
def admin_delete_crop_tip(
    tip_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> MessageResponse:
    crop_tip_service.delete_crop_tip(db=db, tip_id=tip_id)
    return MessageResponse(success=True, message="Crop tip deleted successfully")

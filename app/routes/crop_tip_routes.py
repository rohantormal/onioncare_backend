"""FastAPI routes for Healthy Onion Crop Tips."""

from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.crop_tip_schema import (
    CropTipApiResponse,
    CropTipCategoriesApiResponse,
    CropTipListApiResponse,
    CropTipResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import crop_tip_service


router = APIRouter(prefix="/crop-tips", tags=["Crop Tips"])


@router.get(
    "",
    response_model=CropTipListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List active healthy crop tips",
)
def list_crop_tips(
    language: Literal["English", "Marathi", "Hindi"] | None = Query(
        default=None,
        description="Filter tips by language (English, Marathi, Hindi)",
    ),
    category: str | None = Query(
        default=None,
        max_length=100,
        description="Filter tips by category (e.g., Irrigation, Soil Management)",
    ),
    crop_stage: str | None = Query(
        default=None,
        max_length=100,
        description="Filter tips by onion crop growth stage",
    ),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> CropTipListApiResponse:
    """Return paginated active crop tips filtered by language, category, and stage."""
    data = crop_tip_service.list_crop_tips(
        db=db,
        language=language,
        category=category,
        crop_stage=crop_stage,
        page=page,
        limit=limit,
    )
    return CropTipListApiResponse(
        success=True,
        message="Crop tips retrieved successfully",
        data=data,
    )


@router.get(
    "/categories",
    response_model=CropTipCategoriesApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List available crop tip categories",
)
def list_crop_tip_categories(
    language: Literal["English", "Marathi", "Hindi"] | None = Query(
        default=None,
        description="Optional language filter",
    ),
    db: Session = Depends(get_db),
) -> CropTipCategoriesApiResponse:
    """Return distinct active crop tip categories."""
    categories = crop_tip_service.list_crop_tip_categories(db=db, language=language)
    return CropTipCategoriesApiResponse(
        success=True,
        message="Crop tip categories retrieved successfully",
        data=categories,
    )


@router.get(
    "/{tip_id}",
    response_model=CropTipApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get crop tip details by ID",
    responses={
        404: {"model": ErrorResponse, "description": "Crop tip not found"},
        422: {"model": ErrorResponse, "description": "Invalid UUID"},
    },
)
def get_crop_tip(
    tip_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> CropTipApiResponse:
    """Return details for a single active crop tip."""
    tip = crop_tip_service.get_crop_tip_by_id(db=db, tip_id=tip_id)
    return CropTipApiResponse(
        success=True,
        message="Crop tip retrieved successfully",
        data=CropTipResponse.model_validate(tip),
    )

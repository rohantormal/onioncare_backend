"""FastAPI routes for the Onion Disease Information Library."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.disease_schema import (
    DiseaseApiResponse,
    DiseaseListApiResponse,
    DiseaseResponse,
)
from app.schemas.user_schema import ErrorResponse
from app.services import disease_service


router = APIRouter(prefix="/diseases", tags=["Diseases"])


@router.get(
    "",
    response_model=DiseaseListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="List active onion diseases",
)
def list_diseases(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> DiseaseListApiResponse:
    """Return paginated active disease records from PostgreSQL."""
    data = disease_service.list_diseases(db=db, page=page, limit=limit)
    return DiseaseListApiResponse(
        success=True,
        message="Diseases retrieved successfully",
        data=data,
    )


@router.get(
    "/search",
    response_model=DiseaseListApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Search onion diseases",
)
def search_diseases(
    q: str = Query(
        ...,
        min_length=1,
        max_length=100,
        description="Search query matched against name, scientific name, and description",
    ),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> DiseaseListApiResponse:
    """Search active onion disease records by keyword."""
    data = disease_service.search_diseases(db=db, query=q, page=page, limit=limit)
    return DiseaseListApiResponse(
        success=True,
        message="Disease search completed successfully",
        data=data,
    )


@router.get(
    "/{disease_id}",
    response_model=DiseaseApiResponse,
    status_code=status.HTTP_200_OK,
    summary="Get disease details by ID",
    responses={
        404: {"model": ErrorResponse, "description": "Disease not found"},
        422: {"model": ErrorResponse, "description": "Invalid UUID"},
    },
)
def get_disease(
    disease_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DiseaseApiResponse:
    """Return full details for a single active disease record."""
    disease = disease_service.get_disease_by_id(db=db, disease_id=disease_id)
    return DiseaseApiResponse(
        success=True,
        message="Disease details retrieved successfully",
        data=DiseaseResponse.model_validate(disease),
    )

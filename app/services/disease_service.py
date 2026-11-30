"""Business logic for querying and searching the Onion Disease Library."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.disease import Disease
from app.schemas.common_schema import PaginatedData
from app.schemas.disease_schema import DiseaseResponse
from app.utils.exceptions import NotFoundError
from app.utils.pagination import paginate_select


def list_diseases(
    db: Session,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[DiseaseResponse]:
    """Return paginated active disease library entries from PostgreSQL."""
    stmt = (
        select(Disease)
        .where(Disease.is_active.is_(True))
        .order_by(Disease.name.asc())
    )
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[DiseaseResponse](
        items=[DiseaseResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def search_diseases(
    db: Session,
    query: str,
    page: int = 1,
    limit: int = 10,
) -> PaginatedData[DiseaseResponse]:
    """Search active diseases by name, scientific name, or description."""
    pattern = f"%{query.strip()}%"
    stmt = (
        select(Disease)
        .where(
            Disease.is_active.is_(True),
            or_(
                Disease.name.ilike(pattern),
                Disease.scientific_name.ilike(pattern),
                Disease.description.ilike(pattern),
            ),
        )
        .order_by(Disease.name.asc())
    )
    items, pagination = paginate_select(db=db, stmt=stmt, page=page, limit=limit)
    return PaginatedData[DiseaseResponse](
        items=[DiseaseResponse.model_validate(item) for item in items],
        pagination=pagination,
    )


def get_disease_by_id(db: Session, disease_id: uuid.UUID) -> Disease:
    """Return an active disease record by UUID or raise 404 RESOURCE_NOT_FOUND."""
    disease = db.scalar(
        select(Disease).where(
            Disease.id == disease_id,
            Disease.is_active.is_(True),
        )
    )
    if disease is None:
        raise NotFoundError(
            message="Disease record not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return disease

"""Shared SQLAlchemy 2.x pagination helpers."""

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.schemas.common_schema import PaginationMeta, build_pagination_meta


def paginate_select(
    db: Session,
    stmt: Select[Any],
    page: int,
    limit: int,
) -> tuple[list[Any], PaginationMeta]:
    """Execute a paginated SQLAlchemy 2.x select query and return items plus metadata."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(db.scalar(count_stmt) or 0)

    offset = (page - 1) * limit
    items = list(db.scalars(stmt.offset(offset).limit(limit)).all())
    return items, build_pagination_meta(total=total, page=page, limit=limit)

"""Shared pagination and generic response schemas."""

import math
from typing import Generic, TypeVar

from pydantic import BaseModel


T = TypeVar("T")


class PaginationMeta(BaseModel):
    """Pagination metadata returned with list endpoints."""

    total: int
    page: int
    limit: int
    total_pages: int


class PaginatedData(BaseModel, Generic[T]):
    """Generic container holding paginated items and metadata."""

    items: list[T]
    pagination: PaginationMeta


def build_pagination_meta(total: int, page: int, limit: int) -> PaginationMeta:
    """Compute pagination metadata from total count, page number, and page size."""
    total_pages = math.ceil(total / limit) if total > 0 else 0
    return PaginationMeta(
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
    )

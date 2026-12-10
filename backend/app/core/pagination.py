"""Standardized pagination parameters and SQLAlchemy async query helper."""

from __future__ import annotations

from math import ceil
from typing import Generic, TypeVar

from pydantic import BaseModel, Field
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

T = TypeVar("T")


class PageParams(BaseModel):
    """Query pagination parameters."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=200)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseModel, Generic[T]):
    """Consistent paginated API envelope."""

    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


async def paginate_scalars(
    db: AsyncSession,
    stmt: Select,
    params: PageParams,
) -> tuple[list, int, int]:
    """Execute a paginated SELECT returning (items, total, total_pages)."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    paged = stmt.offset(params.offset).limit(params.page_size)
    items = list((await db.execute(paged)).scalars().all())
    total_pages = max(1, ceil(total / params.page_size)) if total > 0 else 1
    return items, total, total_pages

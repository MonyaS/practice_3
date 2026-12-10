from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select


async def fetch_page(
    session: AsyncSession,
    query: Select,
    offset: int | str | None = None,
    limit: int | str | None = None,
) -> tuple[list, int]:
    """Rows of one page plus the total count of `query` before offset/limit."""
    total = await session.scalar(
        select(func.count()).select_from(query.order_by(None).subquery())
    )
    if offset:
        query = query.offset(int(offset))
    if limit:
        query = query.limit(int(limit))
    result = await session.execute(query)
    return list(result.unique().scalars().all()), int(total or 0)

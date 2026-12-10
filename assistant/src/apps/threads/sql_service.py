from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import asc, desc, select, update
from sqlalchemy.orm import joinedload

from sql_services.models import RunModel, Session, ThreadModel
from sql_services.pagination import fetch_page

if TYPE_CHECKING:
    from apps.threads.thread_class import Thread


async def add_tread(tread: Thread) -> None:
    """Store thread in database.

    Args:
        tread: Thread object to store
    """
    async with Session() as session:
        try:
            session.add(
                ThreadModel(
                    thread_id=tread.thread_id,
                    created_at=tread.created_at,
                    meta=tread.metadata,
                    tool_resources=tread.tool_resources,
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def delete_thread(thread_id: str) -> None:
    """Delete thread from database.

    Args:
        thread_id: Thread ID to delete
    """
    async with Session() as session:
        try:
            thread = await session.scalar(
                select(ThreadModel).where(ThreadModel.thread_id == thread_id)
            )
            await session.delete(thread)
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_thread_obj_from_id(thread_id) -> ThreadModel | None:
    """Retrieve thread by ID.

    Args:
        thread_id: Thread ID to search for

    Returns:
        ThreadModel or None if not found
    """
    async with Session() as session:
        result = await session.execute(
            select(ThreadModel)
            .where(ThreadModel.thread_id == str(thread_id))
            .options(joinedload(ThreadModel.messages))
        )
        return result.unique().scalars().first()


async def update_thread(thread_id: str, update_data: dict) -> None:
    """Update thread in database.

    Args:
        thread_id: Thread ID to update
        update_data: Dictionary of fields to update
    """
    async with Session() as session:
        try:
            if "metadata" in update_data:
                update_data["meta"] = update_data.pop("metadata") or {}
                # modify must not drop the memory key
                current = await session.scalar(
                    select(ThreadModel).where(ThreadModel.thread_id == thread_id)
                )
                old_user_id = (current.meta or {}).get("user_id") if current else None
                if old_user_id and not update_data["meta"].get("user_id"):
                    update_data["meta"] = {
                        **update_data["meta"],
                        "user_id": old_user_id,
                    }
            await session.execute(
                update(ThreadModel)
                .where(ThreadModel.thread_id == thread_id)
                .values(**update_data)
                .execution_options(synchronize_session=False)
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_threads_from_assistant(
    assistant_id,
    after=None,
    before=None,
    limit=None,
    offset=None,
    order=None,
) -> tuple[list[ThreadModel], int]:
    """Retrieve threads associated with an assistant.

    Args:
        assistant_id: Assistant ID to search for
        after: Cursor for pagination - get threads after this timestamp
        before: Cursor for pagination - get threads before this timestamp
        limit: Maximum number of threads to return
        offset: Number of records to skip
        order: Sort order ('asc' or 'desc')

    Returns:
        Tuple with list of ThreadModel objects and total count
    """
    async with Session() as session:
        thread_ids = (
            await session.scalars(
                select(RunModel.thread_id)
                .where(RunModel.assistant_id == assistant_id)
                .distinct()
            )
        ).all()
        if not thread_ids:
            return [], 0

        query = select(ThreadModel).where(ThreadModel.thread_id.in_(thread_ids))
        if after:
            query = query.where(ThreadModel.created_at > after)
        if before:
            query = query.where(ThreadModel.created_at < before)

        if order == "desc":
            query = query.order_by(desc(ThreadModel.created_at))
        else:
            query = query.order_by(asc(ThreadModel.created_at))

        return await fetch_page(session, query, offset, limit)

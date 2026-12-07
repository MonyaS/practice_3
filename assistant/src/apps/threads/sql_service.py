from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import asc, desc
from sqlalchemy.orm import joinedload

from sql_services.models import Session, ThreadModel

if TYPE_CHECKING:
    from apps.threads.thread_class import Thread


def add_tread(tread: Thread):
    """Store thread in database.

    Args:
        tread: Thread object to store
    """
    with Session() as session:
        try:
            vector_doc = ThreadModel(
                thread_id=tread.thread_id,
                created_at=tread.created_at,
                meta=tread.metadata,
                tool_resources=tread.tool_resources,
            )
            session.add(vector_doc)
            session.commit()
        except Exception:
            session.rollback()
            raise


def delete_thread(thread_id: str):
    """Delete thread from database.

    Args:
        thread_id: Thread ID to delete
    """
    with Session() as session:
        try:
            thread = session.query(ThreadModel).filter_by(thread_id=thread_id).first()
            session.delete(thread)
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_thread_obj_from_id(thread_id) -> Thread:
    """Retrieve thread by ID.

    Args:
        thread_id: Thread ID to search for

    Returns:
        Thread object or None if not found
    """

    with Session() as session:
        thread = (
            session.query(ThreadModel)
            .filter_by(thread_id=str(thread_id))
            .options(joinedload(ThreadModel.messages))
            .first()
        )
        return thread


def update_thread(thread_id: str, update_data: dict):
    """Update thread in database.

    Args:
        thread_id: Thread ID to update
        update_data: Dictionary of fields to update
    """

    with Session() as session:
        try:
            if "metadata" in update_data:
                update_data["meta"] = update_data.pop("metadata") or {}
                # modify must not drop the memory key
                current = (
                    session.query(ThreadModel).filter_by(thread_id=thread_id).first()
                )
                old_user_id = (current.meta or {}).get("user_id") if current else None
                if old_user_id and not update_data["meta"].get("user_id"):
                    update_data["meta"] = {
                        **update_data["meta"],
                        "user_id": old_user_id,
                    }
            session.query(ThreadModel).filter_by(thread_id=thread_id).update(
                update_data
            )
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_threads_from_assistant(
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

    with Session() as session:
        # Get all run IDs for this assistant
        from sql_services.models import RunModel

        run_query = (
            session.query(RunModel.thread_id)
            .filter_by(assistant_id=assistant_id)
            .distinct()
        )
        thread_ids = [row[0] for row in run_query.all()]

        if not thread_ids:
            return [], 0

        # Query threads by thread_ids
        query = session.query(ThreadModel).filter(ThreadModel.thread_id.in_(thread_ids))

        if after:
            query = query.filter(ThreadModel.created_at > after)
        if before:
            query = query.filter(ThreadModel.created_at < before)

        if order == "desc":
            query = query.order_by(desc(ThreadModel.created_at))
        else:
            query = query.order_by(asc(ThreadModel.created_at))

        total_count = query.count()

        if offset:
            query = query.offset(int(offset))
        if limit:
            query = query.limit(int(limit))

        return query.all(), total_count

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from sqlalchemy import select, update

from apps.general.validation import merge_metadata
from sql_services.models import MessageFeedbackModel, MessageModel, Session
from sql_services.pagination import fetch_page

if TYPE_CHECKING:
    from apps.messages.message_class import Message

# Set by the service itself (tool_call / summary rows); never taken from a client.
RESERVED_MESSAGE_KEYS = ("type", "kept_from")

# MySQL TEXT holds 65535 bytes; leave headroom for a truncation marker
MAX_CONTENT_BYTES = 65000
TRUNCATION_MARKER = "…[truncated]"


def truncate_content(content: str) -> str:
    if content is None:
        return content
    encoded = content.encode("utf-8")
    if len(encoded) <= MAX_CONTENT_BYTES:
        return content
    # Cut on a byte boundary, then drop the partial trailing char
    return encoded[:MAX_CONTENT_BYTES].decode("utf-8", "ignore") + TRUNCATION_MARKER


async def delete_message(thread_id: str, message_id: str) -> bool:
    """Delete message from database.

    Args:
        thread_id: Thread ID
        message_id: Message ID to delete
    """
    async with Session() as session:
        try:
            row = await session.scalar(
                select(MessageModel).where(
                    MessageModel.thread_id == thread_id,
                    MessageModel.message_id == message_id,
                )
            )
            await session.delete(row)
            await session.commit()
            return True
        except Exception:
            await session.rollback()
            raise


async def add_message(message: Message) -> None:
    """Store message in database.

    Args:
        message: Message object to store
    """
    async with Session() as session:
        try:
            session.add(
                MessageModel(
                    message_id=message.message_id,
                    thread_id=message.thread_id,
                    assistant_id=message.assistant_id,
                    run_id=message.run_id,
                    role=message.role,
                    content=truncate_content(message.content),
                    meta=message.metadata,
                    tool_resources=message.tool_resources,
                    created_at=message.created_at,
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_messages_from_filters(
    thread_id,
    after=None,
    before=None,
    limit=None,
    offset=None,
    order=None,
    run_id=None,
    message_id=None,
) -> tuple[list[MessageModel], int] | MessageModel | None:
    """Get all messages for thread with optional filters.

    Args:
        thread_id: Thread ID to search for
        after: Message ID to get messages after
        before: Message ID to get messages before
        limit: Maximum number of messages to return
        offset: Number for records to skip
        order: Sort order ('asc' or 'desc')
        run_id: Run ID to filter messages by
        message_id: Id of message

    Returns:
        Tuple with list of MessageModel objects and total count, or single MessageModel if message_id provided
    """
    async with Session() as session:
        query = select(MessageModel).where(MessageModel.thread_id == str(thread_id))

        if message_id:
            return await session.scalar(
                query.where(MessageModel.message_id == str(message_id))
            )

        if after:
            query = query.where(MessageModel.created_at > str(after))
        if before:
            query = query.where(MessageModel.created_at < str(before))
        if run_id:
            query = query.where(MessageModel.run_id == str(run_id))

        if order == "desc":
            query = query.order_by(MessageModel.created_at.desc())
        else:
            query = query.order_by(MessageModel.created_at.asc())

        return await fetch_page(session, query, offset, limit)


async def update_message(thread_id: str, message_id: str, update_data: dict) -> None:
    """Update message in database.

    Args:
        thread_id: Thread ID
        message_id: Message ID to update
        update_data: Dictionary of fields to update
    """
    async with Session() as session:
        try:
            where = (
                MessageModel.thread_id == thread_id,
                MessageModel.message_id == message_id,
            )
            if "metadata" in update_data:
                # reserved keys (type, kept_from) are internal: not settable and not erasable by a client
                current = await session.scalar(select(MessageModel).where(*where))
                update_data["meta"] = merge_metadata(
                    update_data.pop("metadata"),
                    current.meta if current else None,
                    RESERVED_MESSAGE_KEYS,
                )
            await session.execute(
                update(MessageModel)
                .where(*where)
                .values(**update_data)
                .execution_options(synchronize_session=False)
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def add_feedback(message_id: str, rating: str, correction: str | None) -> None:
    async with Session() as session:
        try:
            session.add(
                MessageFeedbackModel(
                    message_id=message_id,
                    rating=rating,
                    correction=correction,
                    created_at=int(time.time()),
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def delete_feedback(feedback_id: int) -> bool:
    async with Session() as session:
        try:
            row = await session.get(MessageFeedbackModel, feedback_id)
            if not row:
                return False
            await session.delete(row)
            await session.commit()
            return True
        except Exception:
            await session.rollback()
            raise


async def get_message_by_id(message_id: str) -> MessageModel | None:
    async with Session() as session:
        return await session.scalar(
            select(MessageModel).where(MessageModel.message_id == str(message_id))
        )

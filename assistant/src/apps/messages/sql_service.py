from __future__ import annotations

import time
from typing import TYPE_CHECKING

from apps.general.validation import merge_metadata
from sql_services.models import MessageFeedbackModel, MessageModel, Session

if TYPE_CHECKING:
    from apps.messages.message_class import Message

# Set by the service itself (tool_call / summary rows); never taken from a client.
RESERVED_MESSAGE_KEYS = ("type", "kept_from")

# MySQL TEXT holds 65535 bytes; leave headroom for a truncation marker
_MAX_CONTENT_BYTES = 65000
_TRUNCATION_MARKER = "…[truncated]"


def _truncate_content(content: str) -> str:
    if content is None:
        return content
    encoded = content.encode("utf-8")
    if len(encoded) <= _MAX_CONTENT_BYTES:
        return content
    # Cut on a byte boundary, then drop the partial trailing char
    return encoded[:_MAX_CONTENT_BYTES].decode("utf-8", "ignore") + _TRUNCATION_MARKER


def delete_message(thread_id: str, message_id: str):
    """Delete message from database.

    Args:
        thread_id: Thread ID
        message_id: Message ID to delete
    """
    with Session() as session:
        try:
            run = (
                session.query(MessageModel)
                .filter_by(thread_id=thread_id, message_id=message_id)
                .first()
            )
            session.delete(run)
            session.commit()
            return True
        except Exception:
            session.rollback()
            raise


def add_message(message: Message):
    """Store message in database.

    Args:
        message: Message object to store
    """
    with Session() as session:
        try:
            message = MessageModel(
                message_id=message.message_id,
                thread_id=message.thread_id,
                assistant_id=message.assistant_id,
                run_id=message.run_id,
                role=message.role,
                content=_truncate_content(message.content),
                meta=message.metadata,
                tool_resources=message.tool_resources,
                created_at=message.created_at,
            )
            session.add(message)

            session.commit()
        except Exception:
            session.rollback()
            raise


def get_messages_from_filters(
    thread_id,
    after=None,
    before=None,
    limit=None,
    offset=None,
    order=None,
    run_id=None,
    message_id=None,
) -> tuple[list[MessageModel], int] | MessageModel:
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
    with Session() as session:
        query = session.query(MessageModel).filter_by(thread_id=str(thread_id))

        if message_id:
            query = query.filter_by(message_id=str(message_id))
            return query.first()

        if after:
            query = query.filter(MessageModel.created_at > str(after))
        if before:
            query = query.filter(MessageModel.created_at < str(before))
        if run_id:
            query = query.filter_by(run_id=str(run_id))

        if order == "desc":
            query = query.order_by(MessageModel.created_at.desc())
        else:
            query = query.order_by(MessageModel.created_at.asc())

        total_count = query.count()

        if offset:
            query = query.offset(int(offset))
        if limit:
            query = query.limit(int(limit))

        return query.all(), total_count


def update_message(thread_id: str, message_id: str, update_data: dict):
    """Update message in database.

    Args:
        thread_id: Thread ID
        message_id: Message ID to update
        update_data: Dictionary of fields to update
    """
    with Session() as session:
        try:
            if "metadata" in update_data:
                # reserved keys (type, kept_from) are internal: not settable and not erasable by a client
                current = (
                    session.query(MessageModel)
                    .filter_by(thread_id=thread_id, message_id=message_id)
                    .first()
                )
                update_data["meta"] = merge_metadata(
                    update_data.pop("metadata"),
                    current.meta if current else None,
                    RESERVED_MESSAGE_KEYS,
                )
            session.query(MessageModel).filter_by(
                thread_id=thread_id, message_id=message_id
            ).update(update_data)
            session.commit()
        except Exception:
            session.rollback()
            raise


def add_feedback(message_id: str, rating: str, correction: str | None) -> None:
    with Session() as session:
        try:
            session.add(
                MessageFeedbackModel(
                    message_id=message_id,
                    rating=rating,
                    correction=correction,
                    created_at=int(time.time()),
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_message_by_id(message_id: str) -> MessageModel | None:
    with Session() as session:
        return session.query(MessageModel).filter_by(message_id=str(message_id)).first()

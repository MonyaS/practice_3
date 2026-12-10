from __future__ import annotations

import uuid
from datetime import datetime

from apps.general.validation import merge_metadata
from apps.messages.message_class import Message
from apps.messages.sql_service import (
    RESERVED_MESSAGE_KEYS,
    add_message,
    get_messages_from_filters,
)
from apps.threads.sql_service import add_tread, get_thread_obj_from_id


class Thread:
    def __init__(self, thread_id, messages, metadata, tool_resources, created_at=None):
        self.thread_id = thread_id
        self.messages = messages
        self.metadata = metadata
        self.tool_resources = tool_resources
        if created_at:
            self.created_at = created_at
        else:
            self.created_at = datetime.now().timestamp()  # noqa: DTZ005

    @classmethod
    async def create_thread(cls, data: dict):
        """
        Create thread object
        :param data:
        :return:
        """
        # user_id keys long-term memory: take the client's, or mint one and keep it in the thread
        metadata = dict(data.get("metadata") or {})
        if not metadata.get("user_id"):
            metadata["user_id"] = str(uuid.uuid4())
        thread_obj = cls(
            thread_id=f"thread_{uuid.uuid4()}",
            messages=data.get("messages", []),
            metadata=metadata,
            tool_resources=data.get("tool_resources"),
        )

        # Add thread to
        await add_tread(thread_obj)

        # Create all messages data
        messages_objs = []
        if thread_obj.messages:
            for message_data in thread_obj.messages:
                message = Message(
                    message_id=f"message_{uuid.uuid4()}",
                    thread_id=thread_obj.thread_id,
                    role=message_data["role"],
                    content=message_data["content"],
                    metadata=merge_metadata(
                        message_data.get("metadata"), None, RESERVED_MESSAGE_KEYS
                    ),
                    tool_resources=message_data.get("tool_resources"),
                )
                await add_message(message)
                messages_objs.append(message)
        thread_obj.messages = messages_objs

        return thread_obj

    @classmethod
    async def get_thread_from_id(cls, thread_id):
        thread = await get_thread_obj_from_id(thread_id)

        if not thread:
            return None

        messages, _ = await get_messages_from_filters(thread_id=thread_id)
        messages = [Message.from_db_data(message) for message in messages]

        thread_obj = cls(
            thread_id=thread.thread_id,
            messages=messages,
            metadata=thread.meta,
            tool_resources=thread.tool_resources,
        )
        return thread_obj

    @classmethod
    async def get_threads_from_assistant(cls, assistant_id, **filters):
        """
        Get threads for a specific assistant with pagination support.

        Args:
            assistant_id: The assistant ID to filter threads by
            **filters: Additional filters (after, before, limit, offset, order)

        Returns:
            dict: Response with threads list and pagination info
        """
        from apps.threads.sql_service import get_threads_from_assistant

        threads_list, total_count = await get_threads_from_assistant(
            assistant_id, **filters
        )

        threads_objs = []
        for thread in threads_list:
            messages, _ = await get_messages_from_filters(thread_id=thread.thread_id)
            messages = [Message.from_db_data(message) for message in messages]
            thread_obj = cls(
                thread_id=thread.thread_id,
                messages=messages,
                metadata=thread.meta,
                tool_resources=thread.tool_resources,
                created_at=thread.created_at,
            )
            threads_objs.append(thread_obj)

        return threads_objs, total_count

    def __dict__(self):
        messages_data = [message.__dict__() for message in self.messages]
        return {
            "id": self.thread_id,
            "object": "thread",
            "created_at": self.created_at,
            "metadata": self.metadata,
            "messages": messages_data,
            "tool_resources": self.tool_resources,
        }

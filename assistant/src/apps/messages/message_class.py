from __future__ import annotations

import uuid
from datetime import datetime

from apps.general.utils import get_list_with_pagination
from apps.general.validation import merge_metadata
from apps.memory.fact_class import MAX_FACT_CHARS, Fact
from apps.messages.sql_service import (
    RESERVED_MESSAGE_KEYS,
    add_feedback,
    add_message,
    get_message_by_id,
    get_messages_from_filters,
)
from apps.threads.sql_service import get_thread_obj_from_id
from sql_services.models import MessageModel


class Message:
    def __init__(
        self,
        message_id,
        role,
        content,
        metadata=None,
        tool_resources=None,
        thread_id=None,
        assistant_id=None,
        run_id=None,
        created_at=None,
    ):
        self.message_id = message_id
        self.thread_id = thread_id
        self.assistant_id = assistant_id
        self.run_id = run_id
        self.role = role
        self.content = content
        self.metadata = metadata
        self.tool_resources = tool_resources
        if created_at:
            self.created_at = created_at
        else:
            self.created_at = datetime.now().timestamp()  # noqa: DTZ005

    @classmethod
    async def create_message(cls, data: dict):
        """
        Create mesage object
        :param data:
        :return:
        """
        # Create thread obj
        message_obj = cls(
            message_id=f"msg_{uuid.uuid4()}",
            thread_id=data["thread_id"],
            role=data["role"],
            content=data["content"],
            metadata=merge_metadata(data.get("metadata"), None, RESERVED_MESSAGE_KEYS),
            tool_resources=data.get("tool_resources"),
        )

        # Add thread to
        await add_message(message_obj)

        return message_obj

    @classmethod
    async def get_message_from_id(cls, thread_id, message_id: str):
        """
        Get Message obj from db
        :param message_id:
        :param thread_id:
        :return:
        """
        message = await get_messages_from_filters(
            message_id=message_id, thread_id=thread_id
        )

        if not message:
            return None
        message_obj = cls.from_db_data(message)
        return message_obj

    @staticmethod
    async def messages_list(data: dict) -> dict:
        """
        Get list of messages.
        :param data:
        :return:
        """
        # Create thread obj
        messages, total_count = await get_messages_from_filters(
            thread_id=data["thread_id"],
            after=data.get("after"),
            before=data.get("before"),
            limit=data.get("limit"),
            offset=data.get("offset"),
            order=data.get("order"),
            run_id=data.get("run_id"),
        )

        messages = [Message.from_db_data(message) for message in messages]

        # Hide tool-call requests, tool results and history summaries by default; expose them with ?technical_messages=1
        if not data.get("technical_messages"):
            messages = [
                m
                for m in messages
                if not (
                    m.role == "tool"
                    or (
                        isinstance(m.metadata, dict)
                        and m.metadata.get("type") in ("tool_call", "summary")
                    )
                )
            ]

        messages_data = [message.__dict__() for message in messages]
        return get_list_with_pagination(
            messages_data, data.get("limit"), data.get("offset"), total_count
        )

    @staticmethod
    async def add_feedback(
        message_id: str, rating: str, correction: str | None
    ) -> dict | None:
        """Rate a message; rating=bad with a correction is remembered as a fact of the thread's user.

        Returns the response body, or None when the message does not exist.
        """
        message = await get_message_by_id(message_id)
        if not message:
            return None
        await add_feedback(message_id, rating, correction)
        remembered = False
        if rating == "bad" and correction:
            thread = await get_thread_obj_from_id(message.thread_id)
            user_id = (thread.meta or {}).get("user_id") if thread else None
            if user_id:
                # ponytail: key = feedback:<message_id>, one fact per rated message (a re-rating replaces it).
                await Fact.remember(
                    user_id,
                    f"feedback:{message_id}",
                    correction[:MAX_FACT_CHARS],
                    source="feedback",
                )
                remembered = True
        return {
            "id": message_id,
            "object": "message.feedback",
            "rating": rating,
            "remembered": remembered,
        }

    @classmethod
    def from_db_data(cls, data: MessageModel):
        return cls(
            message_id=data.message_id,
            thread_id=data.thread_id,
            assistant_id=data.assistant_id,
            run_id=data.run_id,
            role=data.role,
            content=data.content,
            metadata=data.meta,
            tool_resources=data.tool_resources,
            created_at=data.created_at,
        )

    def __dict__(self):
        return {
            "id": self.message_id,
            "object": "thread.message",
            "created_at": self.created_at,
            "thread_id": self.thread_id,
            "role": self.role,
            "content": self.content,
            "assistant_id": self.assistant_id,
            "run_id": self.run_id,
            "metadata": self.metadata,
        }

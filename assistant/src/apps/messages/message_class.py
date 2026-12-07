import uuid
from datetime import datetime
from typing import Dict

from apps.general.utils import get_list_with_pagination
from apps.messages.sql_service import get_messages_from_filters, add_message
from sql_services.models import MessageModel
import json

from itstep_logger import get_logger

log = get_logger()



def _load_attachments(raw):
    """Attachments back from the TEXT column.

    Old rows may hold a Python repr instead of JSON (the column was written without
    json.dumps), and a broken value must not take down reading the whole thread —
    so a parse failure degrades to "no attachments" with a warning.
    """
    if raw is None or isinstance(raw, (list, dict)):
        return raw

    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        log.warning("Message attachments are not valid JSON, ignoring: %r", raw[:200])
        return None

class Message:

    def __init__(self, message_id, role, content, attachments=None, metadata=None,
                 tool_resources=None, thread_id=None, assistant_id=None, run_id=None, created_at=None):
        self.message_id = message_id
        self.thread_id = thread_id
        self.assistant_id = assistant_id
        self.run_id = run_id
        self.role = role
        self.content = content
        self.attachments = attachments
        self.metadata = metadata
        self.tool_resources = tool_resources
        if created_at:
            self.created_at = created_at
        else:
            self.created_at = datetime.now().timestamp()

    @classmethod
    def create_message(cls, data: Dict):
        """
        Create mesage object
        :param data:
        :return:
        """
        # Create thread obj
        message_obj = cls(

            message_id=f"msg_{uuid.uuid4()}",
            thread_id=data['thread_id'],
            role=data["role"],
            content=data["content"],
            attachments=data.get("attachments"),
            metadata=data.get("metadata"),

            tool_resources=data.get("tool_resources")
        )

        # Add thread to
        add_message(message_obj)

        return message_obj

    @classmethod
    def get_message_from_id(cls, thread_id, message_id: str):
        """
        Get Message obj from db
        :param message_id:
        :param thread_id:
        :return:
        """
        message = get_messages_from_filters(message_id=message_id, thread_id=thread_id)

        if not message:
            return None
        message_obj = cls.from_db_data(message)
        return message_obj

    @staticmethod
    def messages_list(data: Dict) -> dict:
        """
        Get list of messages.
        :param data:
        :return:
        """
        # Create thread obj
        messages, total_count = get_messages_from_filters(
            thread_id=data['thread_id'],
            after=data.get('after'),
            before=data.get('before'),
            limit=data.get('limit'),
            offset=data.get('offset'),
            order=data.get('order'),
            run_id=data.get('run_id')

        )

        messages = [Message.from_db_data(message) for message in messages]

        # Hide tool-call requests and tool results by default; expose them with ?technical_messages=1
        if not data.get('technical_messages'):
            messages = [
                m for m in messages
                if not (
                    m.role == "tool"
                    or (m.role == "assistant" and isinstance(m.metadata, dict) and m.metadata.get("type") == "tool_call")
                )
            ]

        messages_data = [message.__dict__() for message in messages]
        return get_list_with_pagination(messages_data, data.get('limit'), data.get('offset'), total_count)

    @classmethod
    def from_db_data(cls, data: MessageModel):
        return cls(
            message_id=data.message_id,
            thread_id=data.thread_id,
            assistant_id=data.assistant_id,
            run_id=data.run_id,
            role=data.role,
            content=data.content,
            attachments=_load_attachments(data.attachments),
            metadata=data.meta,
            tool_resources=data.tool_resources,
            created_at=data.created_at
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
            "attachments": self.attachments,
            "metadata": self.metadata
        }

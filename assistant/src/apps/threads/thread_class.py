import uuid
from datetime import datetime
from typing import Dict

from apps.messages.message_class import Message
from apps.messages.sql_service import get_messages_from_filters, add_message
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
            self.created_at = datetime.now().timestamp()

    @classmethod
    def create_thread(cls, data: Dict):
        """
        Create thread object
        :param data:
        :return:
        """
        # Create thread obj
        thread_obj = cls(
            thread_id=f"thread_{uuid.uuid4()}",
            messages=data.get("messages", []),
            metadata=data.get("metadata"),
            tool_resources=data.get("tool_resources"),
        )

        # Add thread to
        add_tread(thread_obj)

        # Create all messages data
        messages_objs = []
        if thread_obj.messages:
            for message_data in thread_obj.messages:
                message = Message(
                    message_id=f"message_{uuid.uuid4()}",
                    thread_id=thread_obj.thread_id,
                    role=message_data["role"],
                    content=message_data["content"],
                    attachments=message_data.get("attachments"),
                    metadata=message_data.get("metadata"),
                    tool_resources=message_data.get("tool_resources"),
                )
                add_message(message)
                messages_objs.append(message)
        thread_obj.messages = messages_objs

        return thread_obj

    @classmethod
    def get_thread_from_id(cls, thread_id):
        thread = get_thread_obj_from_id(thread_id)

        if not thread:
            return None

        messages, _ = get_messages_from_filters(thread_id=thread_id)
        messages = [Message.from_db_data(message) for message in messages]

        thread_obj = cls(
            thread_id=thread.thread_id,
            messages=messages,
            metadata=thread.meta,
            tool_resources=thread.tool_resources,
        )
        return thread_obj

    @classmethod
    def get_threads_from_assistant(cls, assistant_id, **filters):
        """
        Get threads for a specific assistant with pagination support.
        
        Args:
            assistant_id: The assistant ID to filter threads by
            **filters: Additional filters (after, before, limit, offset, order)
        
        Returns:
            dict: Response with threads list and pagination info
        """
        from apps.threads.sql_service import get_threads_from_assistant
        
        threads_list, total_count = get_threads_from_assistant(assistant_id, **filters)
        
        threads_objs = []
        for thread in threads_list:
            messages, _ = get_messages_from_filters(thread_id=thread.thread_id)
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

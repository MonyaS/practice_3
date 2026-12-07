from __future__ import annotations

import json

from flask import Blueprint, jsonify

from apps.general import auth
from apps.general.validation import arguments, body
from apps.messages.docs import (
    FeedbackSchema,
    ListMessagesSchema,
    MessageSchema,
    ModifyMessageRequest,
)
from apps.messages.message_class import Message
from apps.messages.sql_service import (
    delete_message,
    get_messages_from_filters,
    update_message,
)
from apps.threads.sql_service import get_thread_obj_from_id

messages_blueprint = Blueprint("Messages", __name__)


@messages_blueprint.post("/threads/<thread_id>/messages")
@auth.token_required
@body(MessageSchema)
def create_message(data, thread_id):
    """
    Create a new message in a thread.

    Args:
        data (MessageSchema): The message creation request containing message details.
        thread_id (str): The unique identifier of the thread.

    Returns:
        tuple: A tuple containing the created message data (ThreadMessageSchema) and HTTP status code 200.
               Returns a 404 error if the thread is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """

    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    try:
        data["thread_id"] = thread_id
        return Message.create_message(data).__dict__(), 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.get("/threads/<thread_id>/messages")
@auth.token_required
@arguments(ListMessagesSchema)
def list_messages(data, thread_id):
    """
    Retrieve a list of messages in a thread with optional filtering.

    Args:
        data (ListMessagesSchema): The request containing filtering and pagination parameters.
        thread_id (str): The unique identifier of the thread.

    Returns:
        tuple: A tuple containing the list of messages (MessagesListSchema) and HTTP status code 200.
               Returns a 404 error if the thread is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    try:
        data["thread_id"] = thread_id
        return Message.messages_list(data), 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.get("/threads/<thread_id>/messages/<message_id>")
@auth.token_required
def retrieve_messages(thread_id, message_id):
    """
    Retrieve a specific message from a thread.

    Args:
        thread_id (str): The unique identifier of the thread.
        message_id (str): The unique identifier of the message.

    Returns:
        tuple: A tuple containing the message data (ThreadMessageSchema) and HTTP status code 200.
               Returns a 404 error if the thread or message is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    try:
        message = Message.get_message_from_id(thread_id, message_id)
        if message:
            return message.__dict__(), 200
        else:
            return {"error": "Message not found."}, 404
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.post("/threads/<thread_id>/messages/<message_id>")
@auth.token_required
@body(ModifyMessageRequest)
def modify_messages(data, thread_id, message_id):
    """
    Modify an existing message in a thread.

    Args:
        data (ModifyMessageRequest): The request containing the fields to update.
        thread_id (str): The unique identifier of the thread.
        message_id (str): The unique identifier of the message.

    Returns:
        tuple: A tuple containing the updated message data and HTTP status code 200.
               Returns a 404 error if the message is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        if not get_messages_from_filters(thread_id=thread_id, message_id=message_id):
            return {"error": "Message not found."}, 404
        update_message(thread_id, message_id, data)
        message = Message.get_message_from_id(thread_id, message_id)

        return message.__dict__(), 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.delete("/threads/<thread_id>/messages/<message_id>")
@auth.token_required
def delete_messages(thread_id, message_id):
    """
    Delete a specific message from a thread.

    Args:
        thread_id (str): The unique identifier of the thread.
        message_id (str): The unique identifier of the message.

    Returns:
        tuple: A tuple containing the deletion status and HTTP status code 200.
               Returns a 404 error if the message is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        if not get_messages_from_filters(thread_id=thread_id, message_id=message_id):
            return {"error": "Message not found."}, 404
        status = delete_message(thread_id, message_id)
        if status:
            return {
                "id": message_id,
                "object": "thread.message.deleted",
                "deleted": True,
            }, 200
        else:
            return {"error": "Message not found"}, 404
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.post("/messages/<message_id>/feedback")
@auth.token_required
@body(FeedbackSchema)
def message_feedback(data, message_id):
    """
    Rate an assistant message. rating=bad with a correction is remembered as a fact of the thread's user.

    Returns:
        tuple: {"id", "object": "message.feedback", "rating", "remembered"} and HTTP status code 200.
               Returns 404 if the message is not found, 422 on invalid input.
    """
    try:
        result = Message.add_feedback(message_id, data["rating"], data["correction"])
        if result is None:
            return {"error": "Message not found."}, 404
        return result, 200
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}, 500

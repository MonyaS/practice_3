import json

from apps.general.general_docs import ObjectDeletedSchema
from apps.messages.docs import MessageSchema, ListMessagesSchema, ModifyMessageRequest, ThreadMessageSchema, \
    MessagesListSchema
from apps.messages.message_class import Message
from apps.messages.sql_service import update_message, get_messages_from_filters, delete_message
from apps.threads.sql_service import get_thread_obj_from_id
from flask import Blueprint
from flask import jsonify
from itstep_flask_middlewares import auth
from itstep_flask_swagger import token_authenticate, body, arguments, response

messages_blueprint = Blueprint("Messages", __name__)



@messages_blueprint.post("/threads/<thread_id>/messages")
@auth.token_required
@token_authenticate
@body(MessageSchema)
@response(ThreadMessageSchema)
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
        data['thread_id'] = thread_id
        return Message.create_message(data).__dict__(), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.get("/threads/<thread_id>/messages")
@auth.token_required
@token_authenticate
@arguments(ListMessagesSchema)
@response(MessagesListSchema)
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
        data['thread_id'] = thread_id
        return Message.messages_list(data), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.get("/threads/<thread_id>/messages/<message_id>")
@auth.token_required
@token_authenticate
@response(ThreadMessageSchema)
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
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.post("/threads/<thread_id>/messages/<message_id>")
@auth.token_required
@token_authenticate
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
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@messages_blueprint.delete("/threads/<thread_id>/messages/<message_id>")
@auth.token_required
@token_authenticate
@response(ObjectDeletedSchema)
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
                "deleted": True
            }, 200
        else:
            return {"error": "Message not found"}, 404
    except Exception as e:
        return json.dumps({"error": str(e)}), 500

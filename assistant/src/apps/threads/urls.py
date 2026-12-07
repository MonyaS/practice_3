import json

from flask import Blueprint, jsonify
from itstep_flask_middlewares import auth
from itstep_flask_swagger import token_authenticate, body, arguments, response

from apps.threads.sql_service import get_thread_obj_from_id, update_thread, delete_thread
from apps.threads.thread_class import Thread
from apps.threads.docs import CreateTreadSchema, ModifyThreadRequest, ThreadsListSchema
from apps.general.general_docs import ListModelRequest
from apps.assistants.sql_service import get_assistants_from_filter

threads_blueprint = Blueprint("Threads", __name__)


@threads_blueprint.post("/threads")
@auth.token_required
@token_authenticate
@body(CreateTreadSchema)
def create_threads(data):
    try:
        return Thread.create_thread(data).__dict__(), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@threads_blueprint.get("/threads/<thread_id>")
@auth.token_required
@token_authenticate
def retrieve_threads(thread_id):
    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    thread = Thread.get_thread_from_id(thread_id)
    return thread.__dict__(), 200

@threads_blueprint.post("/threads/<thread_id>")
@auth.token_required
@token_authenticate
@body(ModifyThreadRequest)
def modify_threads(data, thread_id):
    try:
        if not get_thread_obj_from_id(thread_id):
            return {"error": "Thread not found."}, 404
        update_thread(thread_id, data)
        thread = Thread.get_thread_from_id(thread_id)
        return thread.__dict__(), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@threads_blueprint.delete("/threads/<thread_id>")
@auth.token_required
@token_authenticate
def delete_threads(thread_id):
    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    try:
        delete_thread(thread_id)
        return {
            "id": thread_id,
            "object": "thread.deleted",
            "deleted": True
        }, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@threads_blueprint.get("/assistants/<assistant_id>/threads")
@auth.token_required
@token_authenticate
@arguments(ListModelRequest)
@response(ThreadsListSchema)
def list_threads_by_assistant(data, assistant_id):
    """
    Retrieve a list of threads for a specific assistant with optional filtering.
    
    Args:
        data (ListModelRequest): The request containing filtering and pagination parameters.
        assistant_id (str): The unique identifier of the assistant.
    
    Returns:
        tuple: A tuple containing the list of threads (ThreadsListSchema) and HTTP status code.
               Returns a 404 error if the assistant is not found.
    """
    if not get_assistants_from_filter(assistant_id=assistant_id):
        return jsonify({"error": "Assistant not found"}), 404
    try:
        threads, total_count = Thread.get_threads_from_assistant(
            assistant_id=assistant_id,
            after=data.get("after"),
            before=data.get("before"),
            limit=data.get("limit"),
            offset=data.get("offset"),
            order=data.get("order")
        )
        return {
            "object": "list",
            "data": [thread.__dict__() for thread in threads],
            "limit": data.get("limit", 20),
            "offset": data.get("offset", 0),
            "total": total_count
        }, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


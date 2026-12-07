from __future__ import annotations

import json

from flask import Blueprint

from apps.assistants.assistant_class import Assistant
from apps.assistants.docs import (
    AssistantsListRequest,
    AssistantStatsRequest,
    CreateAssistantRequest,
    ModifyAssistantRequest,
)
from apps.assistants.sql_service import (
    delete_assistant,
    get_assistants_from_filter,
    update_assistant,
)
from apps.general import auth
from apps.general.validation import arguments, body
from apps.runs.sql_service import get_assistant_run_stats

assistant_blueprint = Blueprint("Assistants", __name__)


@assistant_blueprint.post("/assistants")
@auth.token_required
@body(CreateAssistantRequest)
def create_assistant(data):
    """
    Create a new assistant.

    Args:
        data (CreateAssistantRequest): The assistant creation request containing assistant details.

    Returns:
        tuple: A tuple containing the created assistant data (CreateAssistantResponse) and HTTP status code 200.
               On error, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during assistant creation is caught and returned as an error response.
    """
    try:
        return Assistant.create_assistant(data), 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@assistant_blueprint.get("/assistants")
@auth.token_required
@arguments(AssistantsListRequest)
def list_assistants(data):
    """
    Retrieve a list of all assistants with optional filtering.

    Args:
        data (ListModelRequest): The request containing filtering and pagination parameters.

    Returns:
        tuple: A tuple containing the list of assistants (AssistantsListSchema) and HTTP status code 200.
               On error, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during retrieval is caught and returned as an error response.
    """
    try:
        return Assistant.list_assistants(data), 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@assistant_blueprint.get("/assistants/<assistant_id>")
@auth.token_required
def retrieve_assistant(assistant_id):
    """
    Retrieve a specific assistant by ID.

    Args:
        assistant_id (str): The unique identifier of the assistant to retrieve.

    Returns:
        tuple: A tuple containing the assistant data (CreateAssistantResponse) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during retrieval is caught and returned as an error response.
    """
    try:
        assistant = Assistant.get_assistant_from_id(assistant_id)
        if assistant:
            return assistant.to_dict(), 200
        else:
            return {"error": "Assistant not found."}, 404
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@assistant_blueprint.post("/assistants/<assistant_id>")
@auth.token_required
@body(ModifyAssistantRequest)
def modify_assistants(data, assistant_id):
    """
    Modify an existing assistant.

    Args:
        data (ModifyAssistantRequest): The request containing the fields to update.
        assistant_id (str): The unique identifier of the assistant to modify.

    Returns:
        tuple: A tuple containing the updated assistant data (CreateAssistantResponse) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during modification is caught and returned as an error response.
    """
    try:
        assistant = get_assistants_from_filter(assistant_id=assistant_id)
        if not assistant:
            return {"error": "Assistant not found."}, 404
        update_assistant(assistant_id, data)
        assistant = Assistant.get_assistant_from_id(assistant_id)
        return assistant.to_dict(), 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@assistant_blueprint.delete("/assistants/<assistant_id>")
@auth.token_required
def delete_assistants(assistant_id):
    """
    Delete an assistant by ID.

    Args:
        assistant_id (str): The unique identifier of the assistant to delete.

    Returns:
        tuple: A tuple containing the deletion confirmation (ObjectDeletedSchema) with HTTP status code 200.
               The response includes the assistant ID, object type "assistant.deleted", and deleted=True.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during deletion is caught and returned as an error response.
    """
    try:
        if not get_assistants_from_filter(assistant_id=assistant_id):
            return {"error": "Assistant not found"}, 404
        status = delete_assistant(assistant_id)
        if status:
            return {
                "id": assistant_id,
                "object": "assistant.deleted",
                "deleted": True,
            }, 200
        else:
            return {"error": "Assistant not found"}, 404
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@assistant_blueprint.get("/assistants/<assistant_id>/stats")
@auth.token_required
@arguments(AssistantStatsRequest)
def assistant_stats(data, assistant_id):
    """
    Retrieve aggregated run statistics for an assistant.

    Args:
        data (AssistantStatsRequest): Aggregation window parameters (days).
        assistant_id (str): The unique identifier of the assistant.

    Returns:
        tuple: A tuple containing the stats (AssistantStatsResponse) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if not get_assistants_from_filter(assistant_id=assistant_id):
        return json.dumps({"error": "Assistant not found"}), 404
    try:
        return get_assistant_run_stats(assistant_id, days=data.get("days", 7)), 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500

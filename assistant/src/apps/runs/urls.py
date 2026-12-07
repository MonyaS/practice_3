from __future__ import annotations

import json

from flask import Blueprint, jsonify

from apps.ai_agent.ai_agent_class import LLMAgent
from apps.assistants.sql_service import get_assistants_from_filter
from apps.general import auth
from apps.general.general_docs import ListModelRequest
from apps.general.validation import arguments, body
from apps.runs.docs import (
    ConfirmRunSchema,
    CreateAndRunSchema,
    CreateRunSchema,
    ModifyRunRequest,
)
from apps.runs.run_class import Run
from apps.runs.sql_service import claim_run_for_resume
from apps.threads.sql_service import get_thread_obj_from_id
from apps.threads.thread_class import Thread

runs_blueprint = Blueprint("Runs", __name__)


@runs_blueprint.post("/threads/<thread_id>/runs")
@auth.token_required
@body(CreateRunSchema)
def create_run(data, thread_id):
    """
    Create a new run in a thread.

    Args:
        data (CreateRunSchema): The run creation request containing run details.
        thread_id (str): The unique identifier of the thread.

    Returns:
        tuple: A tuple containing the run execution result and HTTP status code.
               Returns a 404 error if the thread or assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        if not get_thread_obj_from_id(thread_id):
            return jsonify({"error": "Thread not found"}), 404
        if not get_assistants_from_filter(assistant_id=data["assistant_id"]):
            return jsonify({"error": "Assistant not found"}), 404
        data["thread_id"] = thread_id
        run_obj = Run.add_run(data)
        llm = LLMAgent(run_obj)
        return llm.invoke()
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@runs_blueprint.post("/threads/runs")
@auth.token_required
@body(CreateAndRunSchema)
def create_tread_and_run(data: dict):
    """
    Create a new thread and run together.

    Args:
        data (CreateAndRunSchema): The request containing thread and run details.

    Returns:
        tuple: A tuple containing the run execution result and HTTP status code.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        if not get_assistants_from_filter(assistant_id=data["assistant_id"]):
            return jsonify({"error": "Assistant not found"}), 404
        thread_data = data.get("thread", {})
        thread = Thread.create_thread(thread_data)
        data["thread_id"] = thread.thread_id
        run_obj = Run.add_run(data)
        llm = LLMAgent(run_obj)
        return llm.invoke()
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@runs_blueprint.get("/threads/<thread_id>/runs")
@auth.token_required
@arguments(ListModelRequest)
def list_runs(data, thread_id):
    """
    Retrieve a list of runs in a thread with optional filtering.

    Args:
        data (ListModelRequest): The request containing filtering and pagination parameters.
        thread_id (str): The unique identifier of the thread.

    Returns:
        tuple: A tuple containing the list of runs (RunsListSchema) and HTTP status code.
               Returns a 404 error if the thread is not found.
    """
    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    data["thread_id"] = thread_id
    run_obj = Run.runs_list(data)
    return run_obj


@runs_blueprint.get("/threads/<thread_id>/runs/<run_id>")
@auth.token_required
def retrieve_run(thread_id, run_id):
    """
    Retrieve a specific run from a thread.

    Args:
        thread_id (str): The unique identifier of the thread.
        run_id (str): The unique identifier of the run.

    Returns:
        tuple: A tuple containing the run data (RunResponse) and HTTP status code 200.
               Returns a 404 error if the thread or run is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    try:
        run = Run.get_run_from_id(thread_id, run_id)
        if run:
            return run.__dict__, 200
        else:
            return {"error": "Run not found."}, 404
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@runs_blueprint.post("/threads/<thread_id>/runs/<run_id>")
@auth.token_required
@body(ModifyRunRequest)
def modify_run(data, thread_id, run_id):
    """
    Modify an existing run in a thread.

    Args:
        data (ModifyRunRequest): The request containing the fields to update.
        thread_id (str): The unique identifier of the thread.
        run_id (str): The unique identifier of the run.

    Returns:
        tuple: A tuple containing the updated run data and HTTP status code 200.
               Returns a 404 error if the run is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        run = Run.modify_run(thread_id, run_id, data)
        if not run:
            return {"error": "Run not found."}, 404
        return run.__dict__, 200
    except Exception as e:  # noqa: BLE001
        return json.dumps({"error": str(e)}), 500


@runs_blueprint.post("/threads/<thread_id>/runs/<run_id>/confirm")
@auth.token_required
@body(ConfirmRunSchema)
def confirm_run(data, thread_id, run_id):
    """
    Answer the confirmation a run is waiting for (status "requires_action").

    Args:
        data (ConfirmRunSchema): {"approve": true|false}.
        thread_id (str): The unique identifier of the thread.
        run_id (str): The unique identifier of the run.

    Returns:
        tuple: The continued run and HTTP status code 200.
               404 if the run is not found, 409 if it is not waiting for confirmation.
    """
    try:
        run = Run.get_run_for_execution(thread_id, run_id)
        if not run:
            return {"error": "Run not found."}, 404
        if run.status != "requires_action":
            return {
                "error": f"Run is not waiting for confirmation (status: {run.status})."
            }, 409
        # Atomic claim: of two concurrent confirms only one flips the status and may run the tool.
        if not claim_run_for_resume(thread_id, run_id):
            return {"error": "Run is already being confirmed."}, 409
        return LLMAgent(run).resume(data["approve"])
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}, 500

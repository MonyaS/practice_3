import json

from flask import Blueprint, jsonify
from itstep_flask_middlewares import auth
from itstep_flask_swagger import token_authenticate, body, arguments, response

from apps.ai_agent.ai_agent_class import LLMAgent
from apps.general.general_docs import ListModelRequest
from apps.runs.docs import CreateRunSchema, CreateAndRunSchema, ModifyRunRequest, RunResponse, RunsListSchema
from apps.runs.run_class import Run
from apps.assistants.sql_service import get_assistants_from_filter
from apps.runs.sql_service import get_runs_from_filters, update_run
from apps.threads.sql_service import get_thread_obj_from_id
from apps.threads.thread_class import Thread
runs_blueprint = Blueprint("Runs", __name__)


@runs_blueprint.post("/threads/<thread_id>/runs")
@auth.token_required
@token_authenticate
@body(CreateRunSchema)
@response(RunResponse)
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
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@runs_blueprint.post("/threads/runs")
@auth.token_required
@token_authenticate
@body(CreateAndRunSchema)
@response(RunResponse)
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
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@runs_blueprint.get("/threads/<thread_id>/runs")
@auth.token_required
@token_authenticate
@arguments(ListModelRequest)
@response(RunsListSchema)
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
@token_authenticate
@response(RunResponse)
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
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@runs_blueprint.post("/threads/<thread_id>/runs/<run_id>")
@auth.token_required
@token_authenticate
@body(ModifyRunRequest)
@response(RunResponse)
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
        if not get_runs_from_filters(thread_id=thread_id, run_id=run_id):
            return {"error": "Run not found."}, 404
        update_run(thread_id, run_id, data)
        run = Run.get_run_from_id(thread_id, run_id)
        return run.__dict__, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500

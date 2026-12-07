import json

from flask import Blueprint, jsonify
from itstep_flask_middlewares import auth
from itstep_flask_swagger import token_authenticate, body, response

from apps.assistants.assistant_class import Assistant
from apps.assistants.sql_service import get_assistants_from_filter
from apps.flows.docs import (
    CreateStageSchema,
    CreateTransitionSchema,
    FlowInvokeResponse,
    FlowInvokeSchema,
    ModifyStageSchema,
    ModifyTransitionSchema,
    StageResponse,
    StagesListSchema,
    TransitionResponse,
    TransitionsListSchema,
)
from apps.flows.flow_engine import FlowEngine
from apps.flows import sql_service
from apps.messages.message_class import Message
from apps.threads.sql_service import get_thread_obj_from_id

flows_blueprint = Blueprint("Flows", __name__)


@flows_blueprint.post("/assistants/<assistant_id>/stages")
@auth.token_required
@token_authenticate
@body(CreateStageSchema)
@response(StageResponse)
def create_stage(data, assistant_id):
    """
    Create a flow stage for an assistant.

    Args:
        data (CreateStageSchema): Stage name, prompt, tools and is_initial flag.
        assistant_id (str): The unique identifier of the assistant.

    Returns:
        tuple: The created stage (StageResponse) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if not get_assistants_from_filter(assistant_id=assistant_id):
        return jsonify({"error": "Assistant not found"}), 404
    try:
        return sql_service.add_stage(assistant_id, data), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@flows_blueprint.get("/assistants/<assistant_id>/stages")
@auth.token_required
@token_authenticate
@response(StagesListSchema)
def list_stages(assistant_id):
    """
    List flow stages of an assistant.

    Args:
        assistant_id (str): The unique identifier of the assistant.

    Returns:
        tuple: Stage list (StagesListSchema) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
    """
    if not get_assistants_from_filter(assistant_id=assistant_id):
        return jsonify({"error": "Assistant not found"}), 404
    return {"object": "list", "data": sql_service.get_stages_for_assistant(assistant_id)}, 200


@flows_blueprint.get("/stages/<stage_id>")
@auth.token_required
@token_authenticate
@response(StageResponse)
def retrieve_stage(stage_id):
    """
    Retrieve a flow stage.

    Args:
        stage_id (str): The unique identifier of the stage.

    Returns:
        tuple: The stage (StageResponse) and HTTP status code 200.
               Returns a 404 error if the stage is not found.
    """
    stage = sql_service.get_stage(stage_id)
    if not stage:
        return jsonify({"error": "Stage not found"}), 404
    return stage, 200


@flows_blueprint.post("/stages/<stage_id>")
@auth.token_required
@token_authenticate
@body(ModifyStageSchema)
@response(StageResponse)
def modify_stage(data, stage_id):
    """
    Modify a flow stage.

    Args:
        data (ModifyStageSchema): Fields to update (name, prompt, tools, is_initial).
        stage_id (str): The unique identifier of the stage.

    Returns:
        tuple: The updated stage (StageResponse) and HTTP status code 200.
               Returns a 404 error if the stage is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        stage = sql_service.update_stage(stage_id, data)
        if not stage:
            return jsonify({"error": "Stage not found"}), 404
        return stage, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@flows_blueprint.delete("/stages/<stage_id>")
@auth.token_required
@token_authenticate
def delete_stage(stage_id):
    """
    Delete a flow stage together with its transitions.

    Args:
        stage_id (str): The unique identifier of the stage.

    Returns:
        tuple: Deletion confirmation and HTTP status code 200.
               Returns a 404 error if the stage is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        if not sql_service.delete_stage(stage_id):
            return jsonify({"error": "Stage not found"}), 404
        return {"id": stage_id, "object": "flow.stage.deleted", "deleted": True}, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@flows_blueprint.post("/stages/<stage_id>/transitions")
@auth.token_required
@token_authenticate
@body(CreateTransitionSchema)
@response(TransitionResponse)
def create_transition(data, stage_id):
    """
    Create a transition from a stage.

    Args:
        data (CreateTransitionSchema): Target stage, natural-language condition, priority.
        stage_id (str): The source stage identifier.

    Returns:
        tuple: The created transition (TransitionResponse) and HTTP status code 200.
               Returns a 404 error if the source or target stage is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if not sql_service.get_stage(stage_id):
        return jsonify({"error": "Stage not found"}), 404
    if not sql_service.get_stage(data["to_stage_id"]):
        return jsonify({"error": "Target stage not found"}), 404
    try:
        return sql_service.add_transition(stage_id, data), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@flows_blueprint.get("/stages/<stage_id>/transitions")
@auth.token_required
@token_authenticate
@response(TransitionsListSchema)
def list_transitions(stage_id):
    """
    List transitions of a stage.

    Args:
        stage_id (str): The source stage identifier.

    Returns:
        tuple: Transition list (TransitionsListSchema) and HTTP status code 200.
               Returns a 404 error if the stage is not found.
    """
    if not sql_service.get_stage(stage_id):
        return jsonify({"error": "Stage not found"}), 404
    return {"object": "list", "data": sql_service.get_transitions_for_stage(stage_id)}, 200


@flows_blueprint.post("/transitions/<transition_id>")
@auth.token_required
@token_authenticate
@body(ModifyTransitionSchema)
@response(TransitionResponse)
def modify_transition(data, transition_id):
    """
    Modify a transition.

    Args:
        data (ModifyTransitionSchema): Fields to update (to_stage_id, condition, priority).
        transition_id (str): The unique identifier of the transition.

    Returns:
        tuple: The updated transition (TransitionResponse) and HTTP status code 200.
               Returns a 404 error if the transition or target stage is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if data.get("to_stage_id") and not sql_service.get_stage(data["to_stage_id"]):
        return jsonify({"error": "Target stage not found"}), 404
    try:
        transition = sql_service.update_transition(transition_id, data)
        if not transition:
            return jsonify({"error": "Transition not found"}), 404
        return transition, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@flows_blueprint.delete("/transitions/<transition_id>")
@auth.token_required
@token_authenticate
def delete_transition(transition_id):
    """
    Delete a transition.

    Args:
        transition_id (str): The unique identifier of the transition.

    Returns:
        tuple: Deletion confirmation and HTTP status code 200.
               Returns a 404 error if the transition is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        if not sql_service.delete_transition(transition_id):
            return jsonify({"error": "Transition not found"}), 404
        return {"id": transition_id, "object": "flow.transition.deleted", "deleted": True}, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@flows_blueprint.post("/threads/<thread_id>/flow")
@auth.token_required
@token_authenticate
@body(FlowInvokeSchema)
@response(FlowInvokeResponse)
def invoke_flow(data, thread_id):
    """
    Run one turn of the assistant stage flow for a thread.

    The AI router first checks the transition conditions of the current stage
    and moves the thread forward when one is satisfied, then the stage agent
    answers using the stage prompt and stage tools. Messages and the current
    stage are persisted.

    Args:
        data (FlowInvokeSchema): Assistant ID and user message content.
        thread_id (str): The unique identifier of the thread.

    Returns:
        tuple: Agent answer with stage info (FlowInvokeResponse) and HTTP status code 200.
               Returns a 404 error if the thread or assistant is not found.
               Returns a 422 error if the assistant has no initial stage.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if not get_thread_obj_from_id(thread_id):
        return jsonify({"error": "Thread not found"}), 404
    assistant = Assistant.get_assistant_from_id(data["assistant_id"])
    if not assistant:
        return jsonify({"error": "Assistant not found"}), 404

    try:
        Message.create_message({
            "thread_id": thread_id,
            "role": "user",
            "content": data["content"],
        })
        result = FlowEngine(assistant).run(thread_id, data["content"])
        Message.create_message({
            "thread_id": thread_id,
            "role": "assistant",
            "content": result["response"],
            "metadata": {
                "stage_id": result["stage"]["id"],
                "transitioned_from": result["transitioned_from"],
            },
        })
        return {
            "response": result["response"],
            "stage_id": result["stage"]["id"],
            "stage_name": result["stage"]["name"],
            "transitioned_from": result["transitioned_from"],
        }, 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return json.dumps({"error": str(e)}), 500

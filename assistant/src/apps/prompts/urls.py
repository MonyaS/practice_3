import json

from flask import Blueprint
from flask import jsonify
from itstep_flask_middlewares import auth
from itstep_flask_swagger import token_authenticate, body, arguments, response

from apps.assistants.sql_service import get_assistants_from_filter
from apps.general.general_docs import ObjectDeletedSchema
from apps.messages.docs import ModifyMessageRequest
from apps.prompts.docs import PromptSchema, PromptSchemaListItem, ListPromptsSchema, PromptsListSchema, \
    ModifyPromptRequest, PromptVariableSchema, PromptVariableResponse, PromptVariablesListSchema
from apps.prompts.prompt_class import Prompt
from apps.prompts.sql_service import get_prompt_by_id, update_prompt, delete_prompt, get_prompts_from_filters, \
    list_prompt_variables, upsert_prompt_variable, delete_prompt_variable

prompts_blueprint = Blueprint("Prompts", __name__)


@prompts_blueprint.post("/assistants/<assistant_id>/prompts")
@auth.token_required
@token_authenticate
@body(PromptSchema)
@response(PromptSchemaListItem)
def create_prompt(data, assistant_id):
    """
    Create a new prompt for an assistant.
    
    Args:
        data (PromptSchema): The prompt creation request containing prompt details.
        assistant_id (str): The unique identifier of the assistant.
    
    Returns:
        tuple: A tuple containing the created prompt data (PromptSchemaListItem) and HTTP status code 202.
               Returns a 404 error if the assistant is not found.
               Returns a 422 error if a prompt with the same language already exists.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    assistant = get_assistants_from_filter(assistant_id=assistant_id)
    if not assistant:
        return jsonify({"error": "Assistant not found"}), 404
    if get_prompts_from_filters(assistant_id, data['language']):
        return jsonify({"error": "Duplicate prompt error. Prompt with same language already exist."}), 422

    try:
        return Prompt.create_prompt(data, assistant).to_dict(), 202
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@prompts_blueprint.get("/assistants/<assistant_id>/prompts")
@auth.token_required
@token_authenticate
@arguments(ListPromptsSchema)
@response(PromptsListSchema)
def list_prompts(data, assistant_id):
    """
    Retrieve a list of prompts for an assistant with optional filtering.
    
    Args:
        data (ListPromptsSchema): The request containing filtering and pagination parameters.
        assistant_id (str): The unique identifier of the assistant.
    
    Returns:
        tuple: A tuple containing the list of prompts (PromptsListSchema) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    assistant = get_assistants_from_filter(assistant_id=assistant_id)
    if not assistant:
        return jsonify({"error": "Assistant not found"}), 404
    try:
        data['assistant_id'] = assistant_id
        return Prompt.prompt_list(data), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@prompts_blueprint.post("/assistants/<assistant_id>/prompts/<prompt_id>")
@auth.token_required
@token_authenticate
@body(ModifyPromptRequest)
def modify_prompts(data, assistant_id, prompt_id):
    """
    Modify an existing prompt for an assistant.
    
    Args:
        data (ModifyMessageRequest): The request containing the fields to update.
        assistant_id (str): The unique identifier of the assistant.
        prompt_id (str): The unique identifier of the prompt.
    
    Returns:
        tuple: A tuple containing the updated prompt data and HTTP status code 200.
               Returns a 404 error if the prompt is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        prompt = get_prompt_by_id(prompt_id=prompt_id)
        if not prompt:
            return {"error": "Prompt not found."}, 404
        update_prompt(assistant_id, prompt_id, data)
        prompt = get_prompt_by_id(prompt_id=prompt_id)

        return prompt.to_dict(), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@prompts_blueprint.delete("/assistants/<assistant_id>/prompts/<prompt_id>")
@auth.token_required
@token_authenticate
@response(ObjectDeletedSchema)
def delete_prompts(assistant_id, prompt_id):
    """
    Delete a prompt for an assistant.
    
    Args:
        assistant_id (str): The unique identifier of the assistant.
        prompt_id (str): The unique identifier of the prompt.
    
    Returns:
        tuple: A tuple containing the deletion status and HTTP status code 200.
               Returns a 404 error if the prompt is not found.
               Returns a 422 error if trying to delete the last prompt of an assistant.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        assistant = get_assistants_from_filter(assistant_id=assistant_id)
        if not assistant:
            return jsonify({"error": "Assistant not found"}), 404
        data = {'assistant_id': assistant_id}
        prmt_list = Prompt.prompt_list(data)
        if len(prmt_list['data']) == 1:
            return jsonify({"error": "Cant delete last prompt"}), 422
        if not get_prompt_by_id(prompt_id):
            return {"error": "Prompt not found"}, 404
        status = delete_prompt(assistant_id, prompt_id)
        if status:
            return {
                "id": prompt_id,
                "object": "assistant.prompt.deleted",
                "deleted": True
            }, 200
        else:
            return {"error": "Prompt not found"}, 404
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@prompts_blueprint.get("/prompt-variables")
@auth.token_required
@token_authenticate
@response(PromptVariablesListSchema)
def list_prompt_variables_view():
    """
    List global prompt formatting variables.

    Returns:
        tuple: Variable list (PromptVariablesListSchema) and HTTP status code 200.
    """
    return {"object": "list", "data": list_prompt_variables()}, 200


@prompts_blueprint.post("/prompt-variables")
@auth.token_required
@token_authenticate
@body(PromptVariableSchema)
@response(PromptVariableResponse)
def upsert_prompt_variable_view(data):
    """
    Create or update a global prompt formatting variable.

    The value is substituted into prompt placeholders like {name} as a default;
    thread metadata prompt_data still overrides it per thread.

    Args:
        data (PromptVariableSchema): Variable name and default value.

    Returns:
        tuple: The saved variable (PromptVariableResponse) and HTTP status code 200.
               On errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        return upsert_prompt_variable(data["name"], data["value"]), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@prompts_blueprint.delete("/prompt-variables/<name>")
@auth.token_required
@token_authenticate
def delete_prompt_variable_view(name):
    """
    Delete a global prompt formatting variable.

    Args:
        name (str): Placeholder name.

    Returns:
        tuple: Deletion confirmation and HTTP status code 200.
               Returns a 404 error if the variable is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        if not delete_prompt_variable(name):
            return jsonify({"error": "Variable not found"}), 404
        return {"name": name, "object": "prompt.variable.deleted", "deleted": True}, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500

import json

from flask import Blueprint
from flask import jsonify
from itstep_flask_middlewares import auth
from itstep_flask_swagger import token_authenticate, body, arguments, response

from apps.celery_tasks.celery_task_class import CeleryTask
from apps.celery_tasks.docs import CeleryTaskSchema, CeleryTaskSchemaListItem, ListCeleryTasksSchema, \
    CeleryTasksListSchema, ModifyCeleryTaskRequest
from apps.celery_tasks.sql_service import get_periodic_task_by_id, get_periodic_task_by_name, \
    update_periodic_task, delete_periodic_task
from apps.general.general_docs import ObjectDeletedSchema

celery_tasks_blueprint = Blueprint("CeleryTasks", __name__)


@celery_tasks_blueprint.post("/celery-tasks")
@auth.token_required
@token_authenticate
@body(CeleryTaskSchema)
@response(CeleryTaskSchemaListItem)
def create_celery_task(data):
    """
    Create a new periodic celery task.

    Args:
        data (CeleryTaskSchema): The task creation request containing task details
            and exactly one of 'crontab' or 'interval' schedule.

    Returns:
        tuple: A tuple containing the created task data (CeleryTaskSchemaListItem) and HTTP status code 202.
               Returns a 422 error if schedule is missing/ambiguous or a task with the same name already exists.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if bool(data.get("crontab")) == bool(data.get("interval")):
        return jsonify({"error": "Exactly one of 'crontab' or 'interval' schedule is required."}), 422
    if get_periodic_task_by_name(data["name"]):
        return jsonify({"error": "Duplicate task error. Task with same name already exist."}), 422

    try:
        return CeleryTask.create_task(data).to_dict(), 202
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@celery_tasks_blueprint.get("/celery-tasks")
@auth.token_required
@token_authenticate
@arguments(ListCeleryTasksSchema)
@response(CeleryTasksListSchema)
def list_celery_tasks(data):
    """
    Retrieve a list of periodic celery tasks with optional filtering.

    Args:
        data (ListCeleryTasksSchema): The request containing filtering and pagination parameters.

    Returns:
        tuple: A tuple containing the list of tasks (CeleryTasksListSchema) and HTTP status code 200.
               On errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        return CeleryTask.task_list(data), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@celery_tasks_blueprint.get("/celery-tasks/<int:task_id>")
@auth.token_required
@token_authenticate
@response(CeleryTaskSchemaListItem)
def get_celery_task(task_id):
    """
    Retrieve a periodic celery task by id.

    Args:
        task_id (int): The unique identifier of the periodic task.

    Returns:
        tuple: A tuple containing the task data (CeleryTaskSchemaListItem) and HTTP status code 200.
               Returns a 404 error if the task is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        task = CeleryTask.get_task_from_id(task_id)
        if not task:
            return {"error": "Task not found."}, 404
        return task.to_dict(), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@celery_tasks_blueprint.post("/celery-tasks/<int:task_id>")
@auth.token_required
@token_authenticate
@body(ModifyCeleryTaskRequest)
@response(CeleryTaskSchemaListItem)
def modify_celery_task(data, task_id):
    """
    Modify an existing periodic celery task.

    Args:
        data (ModifyCeleryTaskRequest): The request containing the fields to update.
        task_id (int): The unique identifier of the periodic task.

    Returns:
        tuple: A tuple containing the updated task data and HTTP status code 200.
               Returns a 404 error if the task is not found.
               Returns a 422 error if both 'crontab' and 'interval' are provided
               or the new name is already taken by another task.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    if data.get("crontab") and data.get("interval"):
        return jsonify({"error": "Only one of 'crontab' or 'interval' schedule can be provided."}), 422
    try:
        task = get_periodic_task_by_id(task_id=task_id)
        if not task:
            return {"error": "Task not found."}, 404
        if data.get("name") and data["name"] != task.name and get_periodic_task_by_name(data["name"]):
            return jsonify({"error": "Duplicate task error. Task with same name already exist."}), 422

        update_periodic_task(task_id, data)

        return CeleryTask.get_task_from_id(task_id).to_dict(), 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@celery_tasks_blueprint.post("/celery-tasks/<int:task_id>/run")
@auth.token_required
@token_authenticate
def run_celery_task(task_id):
    """
    Dispatch a periodic celery task to the queue immediately, ignoring its schedule.

    Args:
        task_id (int): The unique identifier of the periodic task.

    Returns:
        tuple: The dispatched celery task id and HTTP status code 202.
               Returns a 404 error if the task is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        celery_task_id = CeleryTask.run_task(task_id)
        if celery_task_id is None:
            return {"error": "Task not found."}, 404
        return {"id": str(task_id), "object": "celery.task.run", "celery_task_id": celery_task_id}, 202
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@celery_tasks_blueprint.delete("/celery-tasks/<int:task_id>")
@auth.token_required
@token_authenticate
@response(ObjectDeletedSchema)
def delete_celery_task(task_id):
    """
    Delete a periodic celery task.

    Args:
        task_id (int): The unique identifier of the periodic task.

    Returns:
        tuple: A tuple containing the deletion status and HTTP status code 200.
               Returns a 404 error if the task is not found.
               On other errors, returns a JSON error message and HTTP status code 500.
    """
    try:
        status = delete_periodic_task(task_id)
        if status:
            return {
                "id": str(task_id),
                "object": "celery.task.deleted",
                "deleted": True
            }, 200
        else:
            return {"error": "Task not found"}, 404
    except Exception as e:
        return json.dumps({"error": str(e)}), 500

import json

from flask import Blueprint
from itstep_flask_middlewares import auth
from itstep_flask_swagger import token_authenticate, body, response

from apps.assistants.assistant_class import Assistant
from apps.documents.docs import AddDocumentsRequest, DocumentsListSchema
from apps.documents.milvus_services.milvus_service import load_documents_for_assistant, \
    delete_document_vectors_for_assistant
from apps.documents.sql_service import get_files_for_assistant, get_document_for_assistant, delete_document
from apps.general.general_docs import ObjectDeletedSchema

documents_blueprint = Blueprint("Documents", __name__)


@documents_blueprint.get("/assistants/<assistant_id>/documents")
@auth.token_required
@token_authenticate
@response(DocumentsListSchema)
def list_documents(assistant_id):
    """
    Retrieve a list of documents attached to an assistant.

    Args:
        assistant_id (str): The unique identifier of the assistant.

    Returns:
        tuple: A tuple containing the list of documents (DocumentsListSchema) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during retrieval is caught and returned as an error response.
    """
    try:
        assistant = Assistant.get_assistant_from_id(assistant_id)
        if not assistant:
            return {"error": "Assistant not found."}, 404
        documents = get_files_for_assistant(assistant.assistant_id)
        return {
            "object": "list",
            "data": [document.to_dict() for document in documents]
        }, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@documents_blueprint.post("/assistants/<assistant_id>/documents")
@auth.token_required
@token_authenticate
@body(AddDocumentsRequest)
@response(DocumentsListSchema)
def add_documents(data, assistant_id):
    """
    Attach new documents to an assistant.

    Downloads files by the given URLs, extracts text, stores vectors in the
    assistant's Milvus collection and saves document records to the database.

    Args:
        data (AddDocumentsRequest): The request containing a list of file URLs.
        assistant_id (str): The unique identifier of the assistant.

    Returns:
        tuple: A tuple containing the updated list of documents (DocumentsListSchema) and HTTP status code 200.
               Returns a 404 error if the assistant is not found.
               On other errors, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during processing is caught and returned as an error response.
    """
    try:
        assistant = Assistant.get_assistant_from_id(assistant_id)
        if not assistant:
            return {"error": "Assistant not found."}, 404
        load_documents_for_assistant(assistant, data["file_ids"])
        documents = get_files_for_assistant(assistant.assistant_id)
        return {
            "object": "list",
            "data": [document.to_dict() for document in documents]
        }, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500


@documents_blueprint.delete("/assistants/<assistant_id>/documents/<int:document_id>")
@auth.token_required
@token_authenticate
@response(ObjectDeletedSchema)
def delete_documents(assistant_id, document_id):
    """
    Delete a document attached to an assistant.

    Removes the document vectors from the assistant's Milvus collection and
    deletes the document record from the database.

    Args:
        assistant_id (str): The unique identifier of the assistant.
        document_id (int): The unique identifier of the document to delete.

    Returns:
        tuple: A tuple containing the deletion confirmation (ObjectDeletedSchema) with HTTP status code 200.
               The response includes the document ID, object type "document.deleted", and deleted=True.
               Returns a 404 error if the assistant or document is not found.
               On other errors, returns a JSON error message and HTTP status code 500.

    Raises:
        Exception: Any exception encountered during deletion is caught and returned as an error response.
    """
    try:
        assistant = Assistant.get_assistant_from_id(assistant_id)
        if not assistant:
            return {"error": "Assistant not found."}, 404
        document = get_document_for_assistant(assistant.assistant_id, document_id)
        if not document:
            return {"error": "Document not found."}, 404
        delete_document_vectors_for_assistant(assistant, document.source)
        delete_document(document_id)
        return {
            "id": str(document_id),
            "object": "document.deleted",
            "deleted": True
        }, 200
    except Exception as e:
        return json.dumps({"error": str(e)}), 500

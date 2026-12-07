from __future__ import annotations

from fastapi import APIRouter, Depends

from apps.common.auth import token_required
from apps.common.responses import error, internal_error
from apps.documents.docs import (
    CreateDocumentsRequest,
    DocumentDeletedSchema,
    DocumentIngestSchema,
    DocumentsIngestedSchema,
    DocumentsListSchema,
    UpdateDocumentRequest,
)
from apps.documents.ingest_service import IngestResult, ingest_document
from apps.documents.sql_service import delete_document_record, get_document, get_documents_for_knowledge_base
from apps.documents.validation import validate_content
from apps.knowledge_base.sql_service import get_knowledge_base_by_name

documents_router = APIRouter(tags=["Documents"])


def ingest_response(result: IngestResult) -> dict[str, object]:
    return {
        "doc_id": result.doc_id,
        "status": result.status,
        "chunks_count": result.chunks_count,
        "unchanged": result.unchanged,
    }


@documents_router.post(
    "/knowledge_base/{name}/documents",
    response_model=DocumentsIngestedSchema,
    status_code=201,
    dependencies=[Depends(token_required)],
)
def create_documents_route(data: CreateDocumentsRequest, name: str):
    """Add documents to the knowledge base. Each one is chunked, embedded and stored before the
    response is sent (synchronous). A document whose external_id already exists in the knowledge
    base is updated; identical text is a no-op."""
    try:
        knowledge_base = get_knowledge_base_by_name(name)
        if not knowledge_base:
            return error(404, "Knowledge base not found.")

        # Validate the whole batch before indexing anything
        for index, item in enumerate(data.documents):
            message = validate_content(item)
            if message:
                return error(422, f"documents[{index}]: {message}")

        results = [
            ingest_document(
                knowledge_base_id=knowledge_base.knowledge_base_id,
                external_id=item.external_id,
                text=item.content,
                metadata=item.metadata,
            )
            for item in data.documents
        ]
        return {"documents": [ingest_response(result) for result in results]}
    except Exception as e:
        return internal_error(e, "create documents")


@documents_router.post(
    "/knowledge_base/{name}/documents/{doc_id}",
    response_model=DocumentIngestSchema,
    dependencies=[Depends(token_required)],
)
def update_document_route(data: UpdateDocumentRequest, name: str, doc_id: str):
    """Re-ingest an existing document: replaces its vectors (synchronous)."""
    try:
        knowledge_base = get_knowledge_base_by_name(name)
        if not knowledge_base:
            return error(404, "Knowledge base not found.")
        document = get_document(knowledge_base.knowledge_base_id, doc_id)
        if not document:
            return error(404, "Document not found.")

        message = validate_content(data)
        if message:
            return error(422, message)

        result = ingest_document(
            knowledge_base_id=knowledge_base.knowledge_base_id,
            external_id=document.external_id,
            text=data.content,
            metadata=data.metadata,
            doc_id=doc_id,
        )
        return ingest_response(result)
    except Exception as e:
        return internal_error(e, "update document")


@documents_router.get(
    "/knowledge_base/{name}/documents",
    response_model=DocumentsListSchema,
    dependencies=[Depends(token_required)],
)
def list_documents_route(name: str):
    """List knowledge base documents with their status."""
    try:
        knowledge_base = get_knowledge_base_by_name(name)
        if not knowledge_base:
            return error(404, "Knowledge base not found.")
        documents = get_documents_for_knowledge_base(knowledge_base.knowledge_base_id)
        return {"object": "list", "data": [document.to_dict() for document in documents]}
    except Exception as e:
        return internal_error(e, "list documents")


@documents_router.delete(
    "/knowledge_base/{name}/documents/{doc_id}",
    response_model=DocumentDeletedSchema,
    dependencies=[Depends(token_required)],
)
def delete_document_route(name: str, doc_id: str):
    """Delete a document: the record and its chunks (FK ON DELETE CASCADE)."""
    try:
        knowledge_base = get_knowledge_base_by_name(name)
        if not knowledge_base:
            return error(404, "Knowledge base not found.")
        document = get_document(knowledge_base.knowledge_base_id, doc_id)
        if not document:
            return error(404, "Document not found.")

        delete_document_record(doc_id)
        return {"doc_id": doc_id, "deleted": True}
    except Exception as e:
        return internal_error(e, "delete document")

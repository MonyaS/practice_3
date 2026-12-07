from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from apps.common.auth import token_required
from apps.common.log_events import line
from apps.common.logger import get_logger
from apps.common.responses import error, internal_error
from apps.documents.ingest_service import ingest_document
from apps.documents.sql_service import delete_document_record, get_documents_by_external_id
from apps.knowledge_base.models import KnowledgeBaseModel
from apps.knowledge_base.sql_service import get_knowledge_base_by_name, list_knowledge_bases
from apps.webhooks.docs import DocumentWebhookSchema, UpdateDocumentWebhookRequest, WebhookDocumentModel

log = get_logger()

webhook_router = APIRouter(tags=["Webhooks"])

REMOVE_EVENTS = ("rag.delete", "rag.remove")


def rejected(status_code: int, message: str, knowledge_base: str | None, event: str | None) -> JSONResponse:
    """Error response for a webhook the CMS will not retry successfully (wrong knowledge base,
    missing fields): logged with a stable marker so Kibana can alert on misconfigured
    subscriptions."""
    log.warning(
        line("RAG_WEBHOOK_REJECTED", knowledge_base=knowledge_base, event=event, status=status_code, reason=message)
    )
    return error(status_code, message)


def remove_documents(external_id: str, knowledge_base_ids: List[str] | None = None) -> int:
    """Delete the documents with the given external_id (their chunks go with them, FK ON DELETE
    CASCADE). Limited to the given knowledge bases when knowledge_base_ids is set.
    Returns how many were deleted."""
    documents = get_documents_by_external_id(external_id, knowledge_base_ids=knowledge_base_ids)
    return sum(1 for document in documents if delete_document_record(document.doc_id))


def upsert_document(external_id: str, record: WebhookDocumentModel, knowledge_bases: List[KnowledgeBaseModel]) -> int:
    """Index the record in every given knowledge base (synchronously). The document is matched by
    external_id, so a repeated event updates it; unchanged text is a no-op. Returns how many
    knowledge bases were actually updated."""
    metadata: dict[str, object] = {
        "title": record.title,
        "version": record.version,
        "updated": record.updatedAt,
        "source": record.url,
        "locale": record.language,
        "url": record.url,
        "collection": record.collection.name if record.collection else None,
        "breadcrumbs": record.breadcrumbs,
    }
    updated = 0
    for knowledge_base in knowledge_bases:
        result = ingest_document(
            knowledge_base_id=knowledge_base.knowledge_base_id,
            external_id=external_id,
            text=record.text or "",
            metadata=metadata,
        )
        if not result.unchanged:
            updated += 1
    return updated


@webhook_router.post(
    "/knowledge_base/webhook_update",
    response_model=DocumentWebhookSchema,
    status_code=200,
    dependencies=[Depends(token_required)],
)
def webhook_update_route(data: UpdateDocumentWebhookRequest):
    """CMS webhook: upsert or delete a record in every knowledge base bound to its collection
    (knowledge_base.external_id == payload.model.collection.id)."""
    try:
        external_id = data.payload.id

        if data.event in REMOVE_EVENTS:
            removed = remove_documents(external_id)
            if not removed:
                # Normal for CMS records that were never indexed: not logged as rejected.
                return error(404, "Document not found.")
            return {"status": "Ok.", "knowledge_base_count": removed}

        record = data.payload.model
        if not record:
            return rejected(422, "'payload.model' is required for rag.upsert.", None, data.event)
        if not record.text or not record.text.strip():
            return rejected(422, "'payload.model.text' is required for rag.upsert.", None, data.event)
        if not record.collection:
            return rejected(422, "'payload.model.collection' is required for rag.upsert.", None, data.event)

        knowledge_bases = list_knowledge_bases(external_id=record.collection.id)
        if not knowledge_bases:
            return rejected(404, f"No knowledge bases bound to collection '{record.collection.id}'.", None, data.event)

        return {"status": "Ok.", "knowledge_base_count": upsert_document(external_id, record, knowledge_bases)}
    except Exception as e:
        log.error(line("RAG_WEBHOOK_ERROR", knowledge_base=None, event=data.event, error=f"{type(e).__name__}: {e}"))
        return internal_error(e, "webhook_update")


@webhook_router.post(
    "/knowledge_base/{name}/webhook_update",
    response_model=DocumentWebhookSchema,
    status_code=200,
    dependencies=[Depends(token_required)],
)
def knowledge_base_webhook_update_route(name: str, data: UpdateDocumentWebhookRequest):
    """CMS webhook bound to one knowledge base by its name in the URL: upsert or delete a record
    in this knowledge base only. The record's collection does not affect routing (it is kept as
    metadata), so records from any number of CMS collections can feed one knowledge base.
    Removing a record the knowledge base does not have is a no-op."""
    try:
        knowledge_base = get_knowledge_base_by_name(name)
        if not knowledge_base:
            return rejected(404, "Knowledge base not found.", name, data.event)

        external_id = data.payload.id

        if data.event in REMOVE_EVENTS:
            removed = remove_documents(external_id, knowledge_base_ids=[knowledge_base.knowledge_base_id])
            return {"status": "Ok." if removed else "Nothing to remove.", "knowledge_base_count": removed}

        record = data.payload.model
        if not record:
            return rejected(422, "'payload.model' is required for rag.upsert.", name, data.event)
        if not record.text or not record.text.strip():
            return rejected(422, "'payload.model.text' is required for rag.upsert.", name, data.event)

        return {"status": "Ok.", "knowledge_base_count": upsert_document(external_id, record, [knowledge_base])}
    except Exception as e:
        log.error(line("RAG_WEBHOOK_ERROR", knowledge_base=name, event=data.event, error=f"{type(e).__name__}: {e}"))
        return internal_error(e, "knowledge_base_webhook_update")

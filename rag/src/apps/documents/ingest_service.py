"""Synchronous document ingest: the one code path behind REST, webhooks and the `rag.ingest` CLI.

text -> header (title, version, date, source) -> content hash -> chunks -> embeddings -> pgvector.
The same text + header again is a no-op, so repeated ingests and repeated webhook deliveries are
cheap and idempotent.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from apps.common.logger import get_logger
from apps.documents.models import STATUS_DONE, STATUS_FAILED, DocumentModel
from apps.documents.sql_service import (
    create_document_record,
    finish_document,
    get_document,
    get_documents_by_external_id,
    set_document_status,
    update_document_for_reingest,
)
from apps.documents.vector_search_services.documents_service import build_chunks
from apps.documents.vector_search_services.vector_storage_service import add_chunks, delete_document_vectors

log = get_logger()


@dataclass
class IngestResult:
    doc_id: str
    status: str
    chunks_count: int
    unchanged: bool


def build_header(metadata: dict[str, object]) -> str:
    """`{title} (v{version}, оновлено {updated}) — {source}`; the parts that are absent are left out
    (empty string when there is nothing to show)."""
    dated = [f"v{metadata['version']}"] if metadata.get("version") else []
    if metadata.get("updated"):
        dated.append(f"оновлено {metadata['updated']}")
    header = str(metadata.get("title") or "")
    if dated:
        header = f"{header} ({', '.join(dated)})".strip()
    if metadata.get("source"):
        header = f"{header} — {metadata['source']}" if header else str(metadata["source"])
    return header


def build_indexed_text(text: str, metadata: dict[str, object]) -> str:
    """The text that is chunked and embedded: header, blank line, document text."""
    header = build_header(metadata)
    return f"{header}\n\n{text}" if header else text


def content_hash(indexed_text: str) -> str:
    return hashlib.sha256(indexed_text.encode("utf-8")).hexdigest()


def find_document(knowledge_base_id: str, external_id: str | None, doc_id: str | None) -> DocumentModel | None:
    """The existing record: by doc_id (must exist), else by (knowledge base, external_id)."""
    if doc_id:
        document = get_document(knowledge_base_id, doc_id)
        if not document:
            raise LookupError(f"Document '{doc_id}' not found in the knowledge base.")
        return document
    if external_id:
        found = get_documents_by_external_id(external_id, knowledge_base_ids=[knowledge_base_id])
        return found[0] if found else None
    return None


def ingest_document(
    knowledge_base_id: str,
    external_id: str | None,
    text: str,
    metadata: dict[str, object] | None = None,
    doc_id: str | None = None,
) -> IngestResult:
    """Index `text` into the knowledge base, creating or updating the document record.

    Idempotent: when the indexed text (header included) equals what a finished document already
    holds, nothing is touched. On any failure the document is flagged `failed` with the error text
    and the exception is re-raised (callers answer 500 / exit code 1)."""
    if not text or not text.strip():
        raise ValueError("Document text is empty.")
    metadata = metadata or {}
    source = str(metadata["source"]) if metadata.get("source") else None
    indexed_text = build_indexed_text(text, metadata)
    new_hash = content_hash(indexed_text)

    document = find_document(knowledge_base_id, external_id, doc_id)
    if document and document.status == STATUS_DONE and document.content_hash == new_hash:
        log.info(f"Ingest: document {document.doc_id} unchanged, skipped")
        return IngestResult(document.doc_id, STATUS_DONE, document.chunks_count, unchanged=True)

    if document:
        update_document_for_reingest(document.doc_id, source=source, meta=metadata)
        target_id = document.doc_id
    else:
        target_id = create_document_record(knowledge_base_id, external_id, source, metadata).doc_id

    try:
        chunks = build_chunks(indexed_text, target_id, knowledge_base_id, external_id, source)
        # Old chunks first (no-op for a new document), then the fresh ones with the same doc_id
        delete_document_vectors(target_id)
        add_chunks(chunks)
        finish_document(target_id, chunks_count=len(chunks), content_hash=new_hash)
    except Exception as e:
        log.error(f"Ingest: document {target_id} failed: {e}")
        set_document_status(target_id, STATUS_FAILED, str(e))
        raise
    return IngestResult(target_id, STATUS_DONE, len(chunks), unchanged=False)

from __future__ import annotations

import threading

from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_postgres import PGEngine, PGVectorStore
from sqlalchemy import select

from apps.documents.models import DocumentChunkModel
from config import EMBEDDING_MODEL, VECTOR_TABLE_NAME
from sql_services.db import DATABASE_URI, Session

# Chunk metadata stored as real columns of DocumentChunkModel (the table is created by the
# alembic migration). PGVectorStore puts every other metadata key into langchain_metadata JSON,
# and filters (search, delete) only work on these columns.
METADATA_COLUMNS = ["doc_id", "knowledge_base_id", "external_id", "source", "chunk_index"]

_embeddings: HuggingFaceEmbeddings | None = None
_embeddings_lock = threading.Lock()
_store: PGVectorStore | None = None
_store_lock = threading.Lock()


def get_embeddings() -> HuggingFaceEmbeddings:
    """Local bge-m3 embeddings on CPU, loaded once per process (the first call downloads the model
    from the HF Hub and takes tens of seconds). Vectors are normalized, so cosine == dot product."""
    global _embeddings
    if _embeddings is None:
        with _embeddings_lock:
            if _embeddings is None:
                _embeddings = HuggingFaceEmbeddings(
                    model_name=EMBEDDING_MODEL,
                    model_kwargs={"device": "cpu"},
                    encode_kwargs={"normalize_embeddings": True},
                )
    return _embeddings


def get_vector_store() -> PGVectorStore:
    """PGVectorStore over the chunks table, created once per process. PGVectorStore is async
    inside: its engine runs its own event loop in a background thread, so the sync methods
    are safe to call from FastAPI worker threads and the ingest CLI alike."""
    global _store
    if _store is None:
        embeddings = get_embeddings()
        with _store_lock:
            if _store is None:
                engine = PGEngine.from_connection_string(url=DATABASE_URI, pool_pre_ping=True, pool_recycle=1800)
                _store = PGVectorStore.create_sync(
                    engine=engine,
                    table_name=VECTOR_TABLE_NAME,
                    embedding_service=embeddings,
                    metadata_columns=METADATA_COLUMNS,
                )
    return _store


def delete_document_vectors(doc_id: str) -> None:
    """Remove all chunks of the document (before re-inserting it)."""
    with Session() as session:
        session.query(DocumentChunkModel).filter_by(doc_id=doc_id).delete(synchronize_session=False)
        session.commit()


def fetch_document_chunks(knowledge_base_id: str, doc_ids: list[str]) -> dict[str, list[tuple[int, str]]]:
    """All stored chunks of the given documents: doc_id -> [(chunk_index, text), ...]."""
    if not doc_ids:
        return {}
    query = select(DocumentChunkModel.doc_id, DocumentChunkModel.chunk_index, DocumentChunkModel.content).where(
        DocumentChunkModel.knowledge_base_id == knowledge_base_id, DocumentChunkModel.doc_id.in_(doc_ids)
    )
    chunks: dict[str, list[tuple[int, str]]] = {}
    with Session() as session:
        for doc_id, chunk_index, content in session.execute(query):
            chunks.setdefault(doc_id, []).append((chunk_index, content))
    return chunks


def add_chunks(chunks: list[Document]) -> None:
    """Embed chunks and insert them."""
    get_vector_store().add_documents(chunks)

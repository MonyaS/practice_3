from __future__ import annotations

import math
import threading
import time

from langchain_core.documents import Document

from apps.common.logger import get_logger
from apps.documents.vector_search_services.vector_storage_service import fetch_document_chunks, get_vector_store
from apps.search.assembly import assemble_document, best_chunk_per_document
from apps.search.reranker import CrossEncoderReranker
from config import RERANKER_CANDIDATES, RERANKER_MODEL

log = get_logger()

_reranker: CrossEncoderReranker | None = None
_reranker_lock = threading.Lock()


def get_reranker() -> CrossEncoderReranker:
    """Loaded lazily on the first search (downloads the model on first use), once per process."""
    global _reranker
    if _reranker is None:
        with _reranker_lock:
            if _reranker is None:
                _reranker = CrossEncoderReranker(RERANKER_MODEL)
    return _reranker


def sigmoid(logit: float) -> float:
    # Numerically stable for large negative logits (math.exp overflows past ~709)
    if logit >= 0:
        return 1.0 / (1.0 + math.exp(-logit))
    exp = math.exp(logit)
    return exp / (1.0 + exp)


def rerank_candidates(
    query: str, candidates: list[Document], top_n: int, score_threshold: float
) -> list[tuple[Document, float]]:
    """Rerank candidates: score = sigmoid(logit), drop ones below the threshold, keep the best
    top_n as (doc, score) pairs."""
    if not candidates:
        return []
    pairs = [[query, doc.page_content] for doc in candidates]
    started = time.perf_counter()
    logits = get_reranker().predict(pairs)
    elapsed_ms = (time.perf_counter() - started) * 1000
    log.info(f"Rerank: {len(pairs)} candidates in {elapsed_ms:.0f} ms")
    scored = [(doc, sigmoid(float(logit))) for doc, logit in zip(candidates, logits, strict=True)]
    scored.sort(key=lambda pair: pair[1], reverse=True)
    relevant = [pair for pair in scored if pair[1] >= score_threshold]
    return relevant[:top_n]


def search(knowledge_base_id: str, query: str, limit: int, score_threshold: float) -> list[tuple[Document, float]]:
    """Vector search among the knowledge base's chunks, reranked. Returns one (full document, best
    chunk score) pair per document, sorted by relevance desc: the document text is stitched from
    all its stored chunks, since a single matching chunk is often only part of the answer."""
    store = get_vector_store()
    knowledge_base_filter = {"knowledge_base_id": knowledge_base_id}
    # Over-fetch candidates (several may belong to one document), then rerank.
    started = time.perf_counter()
    candidates = store.similarity_search(query, k=RERANKER_CANDIDATES, filter=knowledge_base_filter)
    elapsed_ms = (time.perf_counter() - started) * 1000
    # k requested, not len(candidates): the unit tests hand back a Mock here
    log.info(f"Vector search: {RERANKER_CANDIDATES} candidates in {elapsed_ms:.0f} ms")
    hits = rerank_candidates(query, candidates, max(limit, RERANKER_CANDIDATES), score_threshold)
    return expand_to_documents(knowledge_base_id, hits, limit)


def expand_to_documents(
    knowledge_base_id: str, hits: list[tuple[Document, float]], limit: int
) -> list[tuple[Document, float]]:
    """One (full document, best chunk score) per document, in relevance order."""
    grouped = best_chunk_per_document(hits)[:limit]
    stored = fetch_document_chunks(knowledge_base_id, [doc_id for doc_id, _, _ in grouped if doc_id])
    documents = []
    for doc_id, chunk, score in grouped:
        parts = stored.get(doc_id) or [(chunk.metadata.get("chunk_index", 0), chunk.page_content)]
        metadata = {key: value for key, value in chunk.metadata.items() if key != "chunk_index"}
        documents.append((Document(page_content=assemble_document(parts), metadata=metadata), score))
    return documents

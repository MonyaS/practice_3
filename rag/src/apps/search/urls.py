from __future__ import annotations

from fastapi import APIRouter, Depends

from apps.common.auth import token_required
from apps.common.log_events import line
from apps.common.logger import get_logger
from apps.common.responses import error, internal_error
from apps.knowledge_base.sql_service import get_knowledge_base_by_name
from apps.search.docs import SearchRequest, SearchResponseSchema
from apps.search.formatting import format_internal
from apps.search.search_service import search

log = get_logger()

search_router = APIRouter(tags=["Search"])


@search_router.post(
    "/knowledge_base/{name}/search",
    response_model=SearchResponseSchema,
    dependencies=[Depends(token_required)],
)
def search_view(data: SearchRequest, name: str):
    """Semantic search in the knowledge base: vector candidates, reranked, returned as full
    document texts."""
    try:
        knowledge_base = get_knowledge_base_by_name(name)
        if not knowledge_base:
            return error(404, "Knowledge base not found.")

        results = search(
            knowledge_base_id=knowledge_base.knowledge_base_id,
            query=data.query,
            limit=data.limit,
            score_threshold=data.score_threshold,
        )
        return format_internal([(doc.page_content, score) for doc, score in results])
    except Exception as e:
        # Stable marker for Kibana alerting: the chatbot gets no answer.
        log.error(line("RAG_SEARCH_ERROR", knowledge_base=name, error=f"{type(e).__name__}: {e}"))
        return internal_error(e, "search")

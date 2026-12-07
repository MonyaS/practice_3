from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from config import RERANKER_SCORE_THRESHOLD


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # bge-m3 truncates long inputs itself; 8000 chars keep the request bounded.
    query: str = Field(..., min_length=1, max_length=8000, description="Semantic search query.")
    limit: int = Field(default=5, ge=1, description="How many documents to return after reranking.")
    score_threshold: float = Field(
        default=RERANKER_SCORE_THRESHOLD,
        description="Minimum reranker relevance, 0..1 (sigmoid of the bge-reranker logit).",
    )


class SearchResponseSchema(BaseModel):
    result: str = Field(
        ...,
        description="Full texts of the found documents (all chunks stitched back together, with the "
        "'title (vN, оновлено D) — source' header), one per document, concatenated with "
        "'\\n---\\n' in relevance order. Empty string when nothing is relevant.",
    )

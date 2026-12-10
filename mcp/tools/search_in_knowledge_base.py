from __future__ import annotations

from pydantic import BaseModel, Field

import rag_client
from performance import monitor_async_performance
from tools.abstract_tool import AbstractTool, catch_tool_errors


class VectorSearchInput(BaseModel):
    query: str = Field(
        description=(
            "One short phrase naming the single thing to look up — how a person would title that "
            "page in the docs. Never widen it: no synonyms, no rephrasings, no sub-questions, no "
            "semicolons or lists. Extra clauses do not improve recall, they blur the vector and "
            "make the match worse. Resolve pronouns to the real subject, drop greetings and "
            "chatter, and keep one topic; to cover a second topic, call the tool again.\n"
            "Good: 'помилка при введенні адреси повернення на сайті'\n"
            "Bad: the same phrase followed by '; чому не зберігається адреса; вимоги до формату; "
            "що робити якщо не приймається'"
        )
    )
    limit: int | None = Field(
        default=3, description="Max chunks to return. Omit for the default (3)."
    )
    score_threshold: float | None = Field(
        default=None,
        description="Minimum relevance score, 0-1. Omit for the default (0.3); lower it if a valid query returns nothing.",
    )


class VectorSearch(AbstractTool):
    name = "search_in_knowledge_base"

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: VectorSearchInput) -> str:
        result = await rag_client.search(args.query, args.limit, args.score_threshold)
        return result or "Нічого релевантного не знайдено."

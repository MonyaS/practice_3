"""HTTP client for the sibling `rag` service (knowledge base search)."""

from __future__ import annotations

import httpx

from config import config

RAG_SEARCH_PATH = "/knowledge_base/{name}/search"


async def search(query: str, limit: int | None, score_threshold: float | None) -> str:
    """Search the knowledge base `MCP_RAG_TASK_NAME` and return the `result` text as is."""
    # rag rejects explicit nulls (422), so unset fields are not sent; `rerank` is left to rag's default.
    body = {
        key: value
        for key, value in {
            "query": query,
            "limit": limit,
            "score_threshold": score_threshold,
        }.items()
        if value is not None
    }
    async with httpx.AsyncClient(
        base_url=config.RAG_BASE_URL,
        headers={"Authorization": f"Bearer {config.RAG_API_TOKEN}"},
        timeout=config.RAG_TIMEOUT,
    ) as client:
        response = await client.post(
            RAG_SEARCH_PATH.format(name=config.MCP_RAG_TASK_NAME), json=body
        )
        response.raise_for_status()
        return response.json()["result"]

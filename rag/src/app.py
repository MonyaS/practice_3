from __future__ import annotations

import config  # noqa: F401  # isort: skip  (expands DATABASE_URL before the DB layer is imported)

import uvicorn
from fastapi import APIRouter, FastAPI

from apps.common.health import health_router
from apps.documents.urls import documents_router
from apps.knowledge_base.urls import knowledge_base_router
from apps.search.urls import search_router
from apps.webhooks import webhook_router

app = FastAPI(title="RAG", description="Knowledge bases, document ingest and semantic search.")

ping_router = APIRouter(tags=["Service"])


@ping_router.get("/ping", include_in_schema=True)
def ping() -> dict[str, str]:
    """Unauthenticated liveness probe (for Docker/k8s). Exposes nothing but 'ok'; the detailed,
    token-protected status lives at /health."""
    return {"status": "ok"}


app.include_router(ping_router)
app.include_router(health_router)
app.include_router(knowledge_base_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(webhook_router)


def start_app() -> None:
    uvicorn.run(app, host="0.0.0.0", port=config.port.get())


if __name__ == "__main__":
    start_app()

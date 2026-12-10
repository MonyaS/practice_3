from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import config
from apps.admin.urls import admin_router
from apps.assistants.urls import assistant_router
from apps.general.errors import register_handlers
from apps.general.metrics import MetricsMiddleware, metrics_router
from apps.general.redis_client import close_redis, open_redis
from apps.jobs.urls import jobs_router
from apps.messages.urls import messages_router
from apps.prompts.urls import prompts_router
from apps.runs.urls import runs_router
from apps.threads.urls import threads_router
from sql_services.models import create_tables

log = logging.getLogger(__name__)

DEV_ENVS = ("local", "dev")

logging.basicConfig(
    level=logging.DEBUG if config.DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await create_tables()
    open_redis()
    try:
        yield
    finally:
        await close_redis()


def create_app() -> FastAPI:
    fastapi_app = FastAPI(title="Assistant API", lifespan=lifespan)
    fastapi_app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
    )
    fastapi_app.add_middleware(MetricsMiddleware)
    register_handlers(fastapi_app)
    # Starlette matches by registration order: runs (`/threads/runs`) must come before threads
    # (`/threads/{thread_id}`) or "runs" would be read as a thread id.
    for router in (
        assistant_router,
        messages_router,
        runs_router,
        threads_router,
        prompts_router,
        jobs_router,
        metrics_router,
        admin_router,
    ):
        fastapi_app.include_router(router)

    @fastapi_app.get("/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return fastapi_app


app = create_app()


def warn_about_config() -> None:
    if not config.ENV:
        log.warning("ENV is not set: binding 0.0.0.0 without reload")
    if not config.AUTHORIZATION_TOKEN:
        log.warning(
            "AUTHORIZATION_TOKEN is empty: every protected endpoint will answer 401"
        )


if __name__ == "__main__":
    warn_about_config()
    if config.ENV in DEV_ENVS:
        uvicorn.run("app:app", host="127.0.0.1", port=config.PORT, reload=True)
    else:
        uvicorn.run(app, host="0.0.0.0", port=config.PORT)

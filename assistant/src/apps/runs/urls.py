from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response, StreamingResponse
from redis.asyncio import Redis

from apps.assistants.sql_service import get_assistants_from_filter
from apps.general import auth
from apps.general.errors import error_response, to_response
from apps.general.general_docs import ListModelRequest
from apps.general.metrics import CACHE_REQUESTS
from apps.general.redis_client import get_redis
from apps.general.request_trace import RequestTrace
from apps.runs.cache import (
    cache_get,
    cache_key,
    cache_put,
    is_cacheable_request,
    is_cacheable_result,
)
from apps.runs.chat import execute, guard, inspect_input
from apps.runs.docs import (
    ConfirmRunSchema,
    CreateAndRunSchema,
    CreateRunSchema,
    ModifyRunRequest,
    RunResponse,
    RunsListSchema,
)
from apps.runs.run_class import Run
from apps.runs.sql_service import claim_run_for_resume
from apps.runs.streaming import stream_run
from apps.threads.sql_service import get_thread_obj_from_id
from apps.threads.thread_class import Thread

runs_router = APIRouter(tags=["Runs"], dependencies=[Depends(auth.token_required)])

# NB: `/threads/runs` must be registered before the `/threads/{thread_id}` routes (see app.py).


@runs_router.post("/threads/{thread_id}/runs")
async def create_run(
    thread_id: str, data: CreateRunSchema, redis: Annotated[Redis, Depends(get_redis)]
) -> JSONResponse:
    """Create a new run in a thread and execute it (the sync agent runs in the threadpool)."""
    try:
        if not await get_thread_obj_from_id(thread_id):
            return error_response("Thread not found", 404)
        assistant = await get_assistants_from_filter(assistant_id=data.assistant_id)
        if not assistant:
            return error_response("Assistant not found", 404)
        payload = data.to_data()
        trace = await RequestTrace.create(
            "/threads/{thread_id}/runs", assistant.assistant_id, payload
        )
        await inspect_input(trace, payload)
        if blocked := await guard(redis, assistant, trace):
            return blocked
        payload["thread_id"] = thread_id
        outcome = await execute(redis, assistant, await Run.add_run(payload), trace)
        return to_response(outcome.result, trace.headers)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@runs_router.post("/threads/runs")
async def create_tread_and_run(
    data: CreateAndRunSchema, redis: Annotated[Redis, Depends(get_redis)]
) -> JSONResponse:
    """Create a new thread and run together. An identical anonymous request is answered from the cache."""
    try:
        assistant = await get_assistants_from_filter(assistant_id=data.assistant_id)
        if not assistant:
            return error_response("Assistant not found", 404)
        payload = data.to_data()
        trace = await RequestTrace.create(
            "/threads/runs", assistant.assistant_id, payload
        )
        await inspect_input(trace, payload)
        key = cache_key(payload, assistant) if is_cacheable_request(payload) else None
        if key:  # a hit costs nothing: no thread, no rate-limit slot, no budget
            cached = await cache_get(redis, key)
            await trace.event(
                "cache_check",
                hit=cached is not None,
                key_sha256=key.removeprefix("cache:"),
            )
            CACHE_REQUESTS.labels("hit" if cached is not None else "miss").inc()
            if cached is not None:
                return JSONResponse(
                    {"cached": True, "answer": cached, "usage": {}},
                    headers=trace.headers,
                )
        if blocked := await guard(redis, assistant, trace):
            return blocked
        thread = await Thread.create_thread(payload.get("thread", {}))
        payload["thread_id"] = thread.thread_id
        outcome = await execute(redis, assistant, await Run.add_run(payload), trace)
        if key and is_cacheable_result(
            outcome.result[0].get("status"), outcome.tools, outcome.tool_failed
        ):
            await cache_put(redis, key, outcome.answer)
        return to_response(outcome.result, trace.headers)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@runs_router.post("/threads/runs/stream")
async def stream_tread_and_run(
    data: CreateAndRunSchema, redis: Annotated[Redis, Depends(get_redis)]
) -> Response:
    """Like POST /threads/runs, answered as Server-Sent Events (run_started, delta, run_completed | error)."""
    try:
        assistant = await get_assistants_from_filter(assistant_id=data.assistant_id)
        if not assistant:
            return error_response("Assistant not found", 404)
        payload = data.to_data()
        trace = await RequestTrace.create(
            "/threads/runs/stream", assistant.assistant_id, payload
        )
        await inspect_input(trace, payload)
        if blocked := await guard(redis, assistant, trace):
            return blocked
        thread = await Thread.create_thread(payload.get("thread", {}))
        payload["thread_id"] = thread.thread_id
        run_obj = await Run.add_run(payload)
        return StreamingResponse(
            stream_run(redis, assistant, run_obj, trace),
            media_type="text/event-stream",
            headers=trace.headers,
        )
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@runs_router.post("/threads/{thread_id}/runs/stream")
async def stream_run_in_thread(
    thread_id: str, data: CreateRunSchema, redis: Annotated[Redis, Depends(get_redis)]
) -> Response:
    """Like POST /threads/{thread_id}/runs, answered as Server-Sent Events."""
    try:
        if not await get_thread_obj_from_id(thread_id):
            return error_response("Thread not found", 404)
        assistant = await get_assistants_from_filter(assistant_id=data.assistant_id)
        if not assistant:
            return error_response("Assistant not found", 404)
        payload = data.to_data()
        trace = await RequestTrace.create(
            "/threads/{thread_id}/runs/stream", assistant.assistant_id, payload
        )
        await inspect_input(trace, payload)
        if blocked := await guard(redis, assistant, trace):
            return blocked
        payload["thread_id"] = thread_id
        return StreamingResponse(
            stream_run(redis, assistant, await Run.add_run(payload), trace),
            media_type="text/event-stream",
            headers=trace.headers,
        )
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@runs_router.get("/threads/{thread_id}/runs", response_model=RunsListSchema)
async def list_runs(
    thread_id: str, data: Annotated[ListModelRequest, Query()]
) -> JSONResponse:
    """Retrieve a list of runs in a thread with optional filtering."""
    if not await get_thread_obj_from_id(thread_id):
        return error_response("Thread not found", 404)
    payload = data.to_data()
    payload["thread_id"] = thread_id
    return JSONResponse(await Run.runs_list(payload))


@runs_router.get("/threads/{thread_id}/runs/{run_id}", response_model=RunResponse)
async def retrieve_run(thread_id: str, run_id: str) -> JSONResponse:
    """Retrieve a specific run from a thread."""
    if not await get_thread_obj_from_id(thread_id):
        return error_response("Thread not found", 404)
    try:
        run = await Run.get_run_from_id(thread_id, run_id)
        if run:
            return JSONResponse(run.__dict__)
        return error_response("Run not found.", 404)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@runs_router.post("/threads/{thread_id}/runs/{run_id}", response_model=RunResponse)
async def modify_run(
    thread_id: str, run_id: str, data: ModifyRunRequest
) -> JSONResponse:
    """Modify an existing run in a thread."""
    try:
        run = await Run.modify_run(thread_id, run_id, data.to_data())
        if not run:
            return error_response("Run not found.", 404)
        return JSONResponse(run.__dict__)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@runs_router.post("/threads/{thread_id}/runs/{run_id}/confirm")
async def confirm_run(
    thread_id: str,
    run_id: str,
    data: ConfirmRunSchema,
    redis: Annotated[Redis, Depends(get_redis)],
) -> JSONResponse:
    """Answer the confirmation a run is waiting for (status "requires_action"): 404 unknown run, 409 not waiting."""
    try:
        run = await Run.get_run_for_execution(thread_id, run_id)
        if not run:
            return error_response("Run not found.", 404)
        if run.status != "requires_action":
            return error_response(
                f"Run is not waiting for confirmation (status: {run.status}).", 409
            )
        assistant = await get_assistants_from_filter(
            assistant_id=run.assistant.assistant_id
        )
        if not assistant:
            return error_response("Assistant not found", 404)
        route = "/threads/{thread_id}/runs/{run_id}/confirm"
        trace = await RequestTrace.create(
            route, assistant.assistant_id, {"approve": data.approve}
        )
        if blocked := await guard(redis, assistant, trace):
            return blocked
        # Atomic claim: of two concurrent confirms only one flips the status and may run the tool.
        if not await claim_run_for_resume(thread_id, run_id):
            return error_response("Run is already being confirmed.", 409)
        outcome = await execute(redis, assistant, run, trace, approve=data.approve)
        return to_response(outcome.result, trace.headers)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)

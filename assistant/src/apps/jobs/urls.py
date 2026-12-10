from __future__ import annotations

import json
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

import config
from apps.assistants.sql_service import get_assistants_from_filter
from apps.general import auth
from apps.general.errors import error_response
from apps.general.metrics import JOBS_IN_FLIGHT
from apps.general.redis_client import get_redis
from apps.general.request_trace import RequestTrace
from apps.jobs.docs import JobCreatedResponse, JobStatusResponse
from apps.runs.chat import execute, guard, inspect_input
from apps.runs.docs import CreateAndRunSchema
from apps.runs.run_class import Run
from apps.threads.thread_class import Thread

jobs_router = APIRouter(tags=["Jobs"], dependencies=[Depends(auth.token_required)])


def job_key(job_id: str) -> str:
    return f"job:{job_id}"


async def save_job(redis: Redis, job_id: str, state: dict) -> None:
    """Job state lives only in Redis and expires after JOB_TTL_S (then GET /jobs/{id} is 404)."""
    await redis.set(
        job_key(job_id),
        json.dumps({"job_id": job_id, **state}, default=str),
        ex=config.JOB_TTL_S,
    )


async def create_thread_and_run(payload: dict) -> Run:
    thread = await Thread.create_thread(payload.get("thread", {}))
    payload["thread_id"] = thread.thread_id
    return await Run.add_run(payload)


async def run_job(
    redis: Redis, assistant, payload: dict, job_id: str, trace: RequestTrace
) -> None:
    """Background body. A restart of the process loses a running job (BackgroundTasks has no persistence)."""
    try:
        await save_job(redis, job_id, {"status": "running"})
        run_obj = await create_thread_and_run(payload)
        outcome = await execute(redis, assistant, run_obj, trace)
        body, status = outcome.result
        if status == 200:
            await save_job(
                redis,
                job_id,
                {"status": "done", "result": {"run": body, "answer": outcome.answer}},
            )
        else:
            await save_job(
                redis,
                job_id,
                {"status": "failed", "error": str(body.get("last_error"))},
            )
    except Exception as e:  # noqa: BLE001
        await save_job(redis, job_id, {"status": "failed", "error": str(e)})
    finally:
        JOBS_IN_FLIGHT.dec()


@jobs_router.post("/jobs", status_code=202, response_model=JobCreatedResponse)
async def create_job(
    data: CreateAndRunSchema,
    background: BackgroundTasks,
    redis: Annotated[Redis, Depends(get_redis)],
) -> JSONResponse:
    """Run a chat request in the background: 202 + job_id now, poll GET /jobs/{job_id} for the answer."""
    assistant = await get_assistants_from_filter(assistant_id=data.assistant_id)
    if not assistant:
        return error_response("Assistant not found", 404)
    payload = data.to_data()
    trace = await RequestTrace.create("/jobs", assistant.assistant_id, payload)
    await inspect_input(trace, payload)
    if blocked := await guard(redis, assistant, trace):
        return blocked
    job_id = f"job_{uuid.uuid4().hex}"
    await save_job(redis, job_id, {"status": "pending"})
    JOBS_IN_FLIGHT.inc()
    background.add_task(run_job, redis, assistant, payload, job_id, trace)
    return JSONResponse(
        {"job_id": job_id, "status": "pending"}, status_code=202, headers=trace.headers
    )


@jobs_router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def retrieve_job(
    job_id: str, redis: Annotated[Redis, Depends(get_redis)]
) -> JSONResponse:
    raw = await redis.get(job_key(job_id))
    if raw is None:
        return error_response("Job not found", 404)
    return JSONResponse(json.loads(raw))

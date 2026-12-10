from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator

from redis.asyncio import Redis

import config
from apps.general.request_trace import RequestTrace
from apps.runs.chat import execute
from apps.runs.run_class import Run


def sse(event: str, data: dict) -> str:
    return (
        f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
    )


def word_chunks(text: str) -> list[str]:
    """Words with their trailing whitespace, so that joining the chunks gives the text back."""
    return re.findall(r"\S+\s*", text)


async def stream_run(
    redis: Redis, assistant, run_obj: Run, trace: RequestTrace
) -> AsyncIterator[str]:
    """SSE of a run: run_started, delta..., run_completed (or error).

    The agent loop is not streaming (it stays sync `invoke`): the run finishes first, then the ready answer
    is cut into words. Rate limit/budget were checked before this generator started, so a 429 is plain JSON.
    """
    yield sse(
        "run_started",
        {
            "run_id": run_obj.run_id,
            "thread_id": run_obj.thread.thread_id,
            "trace_id": trace.trace_id,
        },
    )
    try:
        outcome = await execute(redis, assistant, run_obj, trace)
    except Exception as e:  # noqa: BLE001
        yield sse("error", {"error": str(e), "trace_id": trace.trace_id})
        return
    body, status = outcome.result
    if status != 200:
        yield sse(
            "error", {"error": body.get("last_error"), "trace_id": trace.trace_id}
        )
        return
    for chunk in word_chunks(outcome.answer):
        yield sse("delta", {"text": chunk})
        await asyncio.sleep(config.STREAM_CHUNK_DELAY_S)
    yield sse("run_completed", {"run": body, "trace_id": trace.trace_id})

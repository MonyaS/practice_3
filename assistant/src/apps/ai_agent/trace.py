from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time

import aiofiles
import aiofiles.os

import config

log = logging.getLogger(__name__)

# One JSON object per line, evals/results/<run_id>.jsonl. Event types:
#   run_start        model, max_steps, resumed
#   model_call       step, input_tokens, output_tokens, cached_tokens, cost_usd, latency_ms, tool_calls
#   tool_call        tool, args, result, ok, kind, attempts, fault, error, cached
#   requires_action  tool, args, tool_call_id, idempotency_key
#   mcp_unavailable  error  (MCP server unreachable; the run continues without MCP tools)
#   run_end          stop_reason, steps, input_tokens, output_tokens, cached_tokens, total_tokens, cost_usd
EVENT_TYPES = (
    "run_start",
    "model_call",
    "tool_call",
    "requires_action",
    "mcp_unavailable",
    "run_end",
)
RESULT_LIMIT = 4000


def build_record(
    event_types: tuple[str, ...],
    id_field: str,
    run_id: str,
    event_type: str,
    fields: dict,
) -> dict:
    if event_type not in event_types:
        raise ValueError(f"unknown trace event: {event_type}")
    if isinstance(fields.get("result"), str) and len(fields["result"]) > RESULT_LIMIT:
        fields["result"] = fields["result"][:RESULT_LIMIT] + "…[truncated]"
    return {"ts": time.time(), id_field: run_id, "type": event_type, **fields}


class Tracer:
    """Sync tracer of a run. It is only used from the agent loop, which runs in a worker thread
    (never on the event loop), so plain blocking file writes are fine here. Request-level events
    on the event loop go through the aiofiles-based `AsyncTracer` instead."""

    event_types: tuple[str, ...] = EVENT_TYPES
    id_field = "run_id"

    def __init__(self, run_id: str, directory: str | None = None) -> None:
        self.run_id = run_id
        self.directory = directory or config.TRACE_DIR
        self.path = os.path.join(self.directory, f"{run_id}.jsonl")
        self.lock = threading.Lock()
        self.enabled = True
        try:
            os.makedirs(self.directory, exist_ok=True)
        except OSError:
            log.warning(
                "Trace directory %s is not writable", self.directory, exc_info=True
            )
            self.enabled = False

    def event(self, event_type: str, **fields) -> dict:
        record = build_record(
            self.event_types, self.id_field, self.run_id, event_type, fields
        )
        line = json.dumps(record, ensure_ascii=False, default=str)
        if self.enabled:
            try:
                with self.lock, open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError:
                log.warning("Could not write trace %s", self.path, exc_info=True)
        return record


class AsyncTracer:
    """Same JSONL format as `Tracer`, written with aiofiles so the event loop is never blocked."""

    event_types: tuple[str, ...] = EVENT_TYPES
    id_field = "run_id"

    def __init__(self, run_id: str, directory: str | None = None) -> None:
        self.run_id = run_id
        self.directory = directory or config.TRACE_DIR
        self.path = os.path.join(self.directory, f"{run_id}.jsonl")
        self.lock = asyncio.Lock()
        self.enabled = True
        self.dir_ready = False

    async def event(self, event_type: str, **fields) -> dict:
        record = build_record(
            self.event_types, self.id_field, self.run_id, event_type, fields
        )
        line = json.dumps(record, ensure_ascii=False, default=str)
        if self.enabled:
            try:
                async with self.lock:
                    if not self.dir_ready:
                        await aiofiles.os.makedirs(self.directory, exist_ok=True)
                        self.dir_ready = True
                    async with aiofiles.open(self.path, "a", encoding="utf-8") as f:
                        await f.write(line + "\n")
            except OSError:
                log.warning("Could not write trace %s", self.path, exc_info=True)
        return record


def read_trace(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

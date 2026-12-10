from __future__ import annotations

import hashlib
import json
import os
import uuid

import config
from apps.ai_agent.trace import AsyncTracer

# Request-level events, one JSONL per request: <TRACE_DIR>/requests/<trace_id>.jsonl. Never raw text:
# only sha256 + length, so a trace can be shared without leaking user data.
#   request_received  route, assistant_id, body_sha256, body_len
#   rate_limit_check  allowed, reason
#   cache_check       hit, key_sha256
#   guardrails        pii_in_input, injection_in_input
#   run_linked        run_id  (trace_id -> the run's own trace <TRACE_DIR>/<run_id>.jsonl)
REQUEST_EVENT_TYPES = (
    "request_received",
    "rate_limit_check",
    "cache_check",
    "guardrails",
    "run_linked",
)
HEADER = "X-Trace-Id"


class RequestTracer(AsyncTracer):
    event_types = REQUEST_EVENT_TYPES
    id_field = "trace_id"


def digest(value: object) -> dict[str, int | str]:
    raw = (
        value
        if isinstance(value, str)
        else json.dumps(value, sort_keys=True, default=str, ensure_ascii=False)
    )
    return {"sha256": hashlib.sha256(raw.encode()).hexdigest(), "len": len(raw)}


class RequestTrace:
    def __init__(self, route: str, assistant_id: str, body: object) -> None:
        self.trace_id = f"req_{uuid.uuid4().hex}"
        self.tracer = RequestTracer(
            self.trace_id, os.path.join(config.TRACE_DIR, "requests")
        )

    @classmethod
    async def create(cls, route: str, assistant_id: str, body: object) -> RequestTrace:
        """Build the trace and write its first event (`request_received`)."""
        trace = cls(route, assistant_id, body)
        info = digest(body)
        await trace.event(
            "request_received",
            route=route,
            assistant_id=assistant_id,
            body_sha256=info["sha256"],
            body_len=info["len"],
        )
        return trace

    async def event(self, event_type: str, **fields: object) -> None:
        await self.tracer.event(event_type, **fields)

    @property
    def headers(self) -> dict[str, str]:
        return {HEADER: self.trace_id}

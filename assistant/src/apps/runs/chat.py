from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field

from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from apps.ai_agent.ai_agent_class import LLMAgent
from apps.ai_agent.guardrails import count_pii, looks_like_injection
from apps.general.budget import check_budget
from apps.general.metrics import GUARDRAIL_BLOCKS, LIMIT_BLOCKS, observe_answer
from apps.general.rate_limit import check_rate_limit
from apps.general.request_trace import RequestTrace
from apps.runs.answer import run_outcome
from apps.runs.limits import charge_run
from apps.runs.run_class import Run

ANSWER_STATUSES = ("completed", "incomplete")


@dataclass
class ChatOutcome:
    result: tuple[dict, int]
    answer: str = ""
    tools: set[str] = field(default_factory=set)
    # At least one tool failed / was unavailable (or MCP was down): the answer may be a "can't find"
    # text built on missing data, so it must never be cached.
    tool_failed: bool = False


def user_texts(payload: dict) -> list[str]:
    """Every user-supplied text of a run request (only used to count hits, never stored or logged)."""
    messages = list((payload.get("thread") or {}).get("messages") or [])
    messages += payload.get("additional_messages") or []
    texts = [m["content"] for m in messages if isinstance(m.get("content"), str)]
    return [*texts, *(t for t in [payload.get("instructions")] if t)]


async def inspect_input(trace: RequestTrace, payload: dict) -> None:
    """Request-level guardrails event: PII is masked later (before the model), injection in the user's own
    text is only flagged - it is the user's own session, and blocking would punish legitimate wording."""
    texts = user_texts(payload)
    pii = sum(count_pii(t) for t in texts)
    injection = any(looks_like_injection(t) for t in texts)
    if pii:
        GUARDRAIL_BLOCKS.labels("pii_masked").inc(pii)
    if injection:
        GUARDRAIL_BLOCKS.labels("input_injection").inc()
    await trace.event("guardrails", pii_in_input=pii, injection_in_input=injection)


async def guard(redis: Redis, assistant, trace: RequestTrace) -> JSONResponse | None:
    """Rate limit, then daily budget: the first one that trips answers 429 before the model is touched."""
    blocked = await check_rate_limit(redis, assistant) or await check_budget(
        redis, assistant
    )
    reason = json.loads(bytes(blocked.body))["error"] if blocked else None
    await trace.event("rate_limit_check", allowed=blocked is None, reason=reason)
    if blocked:
        LIMIT_BLOCKS.labels(
            "rate_limit" if reason == "rate_limit_exceeded" else "daily_budget"
        ).inc()
        blocked.headers.update(trace.headers)
    return blocked


# Strong references to in-flight run tasks: the event loop only keeps weak ones, and a run must
# outlive a cancelled request (see `execute`).
RUN_TASKS: set[asyncio.Task] = set()


async def run_and_charge(
    redis: Redis,
    assistant,
    run_obj: Run,
    trace: RequestTrace,
    approve: bool | None,
) -> ChatOutcome:
    before = dict(run_obj.usage or {})
    agent = LLMAgent(run_obj)
    result: tuple[dict, int] | None = None
    try:
        result = await (agent.invoke() if approve is None else agent.resume(approve))
        body = result[0]
        await trace.event("run_linked", run_id=body["id"])
        if body.get("status") in ANSWER_STATUSES:
            answer, tools = await run_outcome(body["thread_id"], body["id"])
            outcome = ChatOutcome(result, answer, tools, agent.tool_failed)
        else:
            outcome = ChatOutcome(result, tool_failed=agent.tool_failed)
        if body.get("status") == "completed":
            observe_answer(outcome.answer)
        return outcome
    finally:
        # The tokens are spent whatever happened after the model call: always debit the budget.
        if (
            result is None and agent.loop_usage
        ):  # crashed after the model answered (e.g. DB error in finish())
            usage = LLMAgent.merge_usage(before, agent.loop_usage)
            result = ({"id": run_obj.run_id, "usage": usage}, 500)
        if result is not None:
            await charge_run(redis, assistant, result, before)


async def execute(
    redis: Redis,
    assistant,
    run_obj: Run,
    trace: RequestTrace,
    approve: bool | None = None,
) -> ChatOutcome:
    """Run (or resume, when `approve` is set) the agent, then charge the budget.

    The run is a separate task awaited through `asyncio.shield`: when the client disconnects (an SSE
    stream is cancelled by Starlette) the waiting request is cancelled, but the run and its budget
    charge still finish - the model has already been paid for.
    """
    task = asyncio.ensure_future(
        run_and_charge(redis, assistant, run_obj, trace, approve)
    )
    RUN_TASKS.add(task)
    task.add_done_callback(RUN_TASKS.discard)
    return await asyncio.shield(task)

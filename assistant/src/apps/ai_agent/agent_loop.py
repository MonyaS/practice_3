from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from langchain_core.messages import AIMessage, BaseMessage, ToolCall, ToolMessage

import config
from apps.ai_agent.guardrails import mask_messages
from apps.ai_agent.tool_layer import (
    KIND_NEEDS_CONFIRMATION,
    KIND_TIMEOUT,
    STOPPING_KINDS,
    ToolLayer,
)
from apps.ai_agent.tools.debug_middleware import calculate_cost, pricing_model, usage_of
from apps.ai_agent.trace import Tracer

log = logging.getLogger(__name__)


class StopReason(str, Enum):
    ANSWER = "answer"
    MAX_STEPS = "max_steps"
    BUDGET = "budget"
    TIMEOUT = "timeout"
    ERROR = "error"
    # Not a final state: the run is paused until POST .../confirm.
    REQUIRES_ACTION = "requires_action"


NOTICES = {
    StopReason.MAX_STEPS: "Не вдалося завершити відповідь: вичерпано ліміт кроків.",
    StopReason.BUDGET: "Не вдалося завершити відповідь: вичерпано бюджет запиту.",
    StopReason.TIMEOUT: "Не вдалося завершити відповідь: вичерпано час виконання.",
    StopReason.ERROR: "Не вдалося завершити відповідь через помилку.",
}


@dataclass
class LoopResult:
    stop_reason: StopReason
    text: str
    new_messages: list[BaseMessage] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    required_action: dict | None = None
    error: str | None = None  # set only when the model call itself failed

    @property
    def run_status(self) -> str:
        if self.stop_reason == StopReason.ANSWER:
            return "completed"
        if self.stop_reason == StopReason.REQUIRES_ACTION:
            return "requires_action"
        if self.error:
            return "fail"
        return "incomplete"


def text_of(message: BaseMessage) -> str:
    return str(message.text)  # .text is a property (a str subclass) in langchain >= 1.x


def dangling_tool_calls(messages: list[BaseMessage]) -> list[ToolCall]:
    """Tool calls of the last AI message that have no ToolMessage yet (e.g. paused for confirmation)."""
    answered: set[str] = set()
    for message in reversed(messages):
        if isinstance(message, ToolMessage):
            answered.add(message.tool_call_id)
        elif isinstance(message, AIMessage) and message.tool_calls:
            return [c for c in message.tool_calls if c["id"] not in answered]
        else:
            return []
    return []


class AgentLoop:
    """Hand-written tool-calling loop: model.bind_tools() + while, with visible limits and stop reasons.

    `model` must already have its tools bound. History is `messages` (system message first); everything the
    loop produces is returned in `LoopResult.new_messages` so the caller persists it.
    """

    def __init__(
        self,
        model,
        tool_layer: ToolLayer,
        tracer: Tracer,
        model_name: str | None = None,
        max_steps: int | None = None,
        max_tokens: int | None = None,
        budget_usd: float | None = None,
        request_timeout_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.model = model
        self.tools = tool_layer
        self.tracer = tracer
        self.model_name = model_name
        self.max_steps = config.MAX_STEPS if max_steps is None else max_steps
        self.max_tokens = config.MAX_TOKENS if max_tokens is None else max_tokens
        self.budget_usd = config.BUDGET_USD if budget_usd is None else budget_usd
        self.request_timeout_s = (
            config.REQUEST_TIMEOUT_S if request_timeout_s is None else request_timeout_s
        )
        self.clock = clock
        # Live token totals of the current run(): readable even when run() raises midway.
        self.usage: dict = {}

    def run(
        self,
        messages: list[BaseMessage],
        approvals: dict[str | None, bool] | None = None,
    ) -> LoopResult:
        approvals = approvals or {}
        history = list(messages)
        new: list[BaseMessage] = []
        totals = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": 0,
            "cost_usd": 0.0,
            "steps": 0,
        }
        self.usage = totals
        started = self.clock()
        pending = dangling_tool_calls(history)
        self.tracer.event(
            "run_start",
            model=self.model_name,
            max_steps=self.max_steps,
            resumed=bool(pending),
        )

        def add(message: BaseMessage) -> None:
            history.append(message)
            new.append(message)

        def finish(
            reason: StopReason, text: str | None = None, error: str | None = None
        ) -> LoopResult:
            for (
                call
            ) in pending:  # keep the history valid: every tool call gets an answer
                add(
                    ToolMessage(
                        content="Not executed: the run was stopped.",
                        tool_call_id=call["id"],
                        name=call["name"],
                    )
                )
            if text is None:
                partial = next(
                    (
                        text_of(m)
                        for m in reversed(new)
                        if isinstance(m, AIMessage) and text_of(m)
                    ),
                    "",
                )
                text = NOTICES[reason] + (f"\n\n{partial}" if partial else "")
            add(AIMessage(content=text))
            self.tracer.event(
                "run_end", stop_reason=reason.value, error=error, **totals
            )
            return LoopResult(reason, text, new, dict(totals), error=error)

        while True:
            while pending:
                call = pending[0]
                outcome = self.tools.execute(call, approvals.get(call["id"]))
                if outcome.kind == KIND_NEEDS_CONFIRMATION:
                    required = {
                        "type": "confirm_tool_call",
                        "tool_call_id": call["id"],
                        "tool": call["name"],
                        "args": call.get("args") or {},
                        "idempotency_key": outcome.idempotency_key,
                    }
                    self.tracer.event(
                        "requires_action",
                        **{k: v for k, v in required.items() if k != "type"},
                    )
                    return LoopResult(
                        StopReason.REQUIRES_ACTION,
                        "",
                        new,
                        dict(totals),
                        required_action=required,
                    )
                pending.pop(0)
                add(
                    ToolMessage(
                        content=outcome.text, tool_call_id=call["id"], name=call["name"]
                    )
                )
                if outcome.kind in STOPPING_KINDS:
                    reason = (
                        StopReason.TIMEOUT
                        if outcome.kind == KIND_TIMEOUT
                        else StopReason.ERROR
                    )
                    return finish(reason, text=outcome.text)

            # Limits are checked before every model call, after all tool results are in the history.
            if self.clock() - started >= self.request_timeout_s:
                return finish(StopReason.TIMEOUT)
            if totals["total_tokens"] >= self.max_tokens or (
                self.budget_usd and totals["cost_usd"] >= self.budget_usd
            ):
                return finish(StopReason.BUDGET)
            if totals["steps"] >= self.max_steps:
                return finish(StopReason.MAX_STEPS)

            call_started = self.clock()
            try:
                ai = self.model.invoke(
                    mask_messages(history)
                )  # PII never leaves; DB/`new` keep the originals
            except Exception as e:
                log.exception("Model call failed")
                return finish(
                    StopReason.ERROR, text=f"Помилка моделі: {e}", error=str(e)
                )

            usage = usage_of(ai)
            answered_by = pricing_model(
                (ai.response_metadata or {}).get("model_name"), self.model_name
            )
            cost = calculate_cost(
                answered_by,
                usage["input_tokens"],
                usage["output_tokens"],
                usage["cached_tokens"],
            )["total_cost"]
            totals["steps"] += 1
            totals["input_tokens"] += usage["input_tokens"]
            totals["output_tokens"] += usage["output_tokens"]
            totals["cached_tokens"] += usage["cached_tokens"]
            totals["total_tokens"] += usage["input_tokens"] + usage["output_tokens"]
            totals["cost_usd"] += cost
            self.tracer.event(
                "model_call",
                step=totals["steps"],
                model=answered_by,
                **usage,
                cost_usd=cost,
                latency_ms=int((self.clock() - call_started) * 1000),
                tool_calls=[c["name"] for c in ai.tool_calls],
            )
            add(ai)

            if not ai.tool_calls:
                self.tracer.event(
                    "run_end", stop_reason=StopReason.ANSWER.value, error=None, **totals
                )
                return LoopResult(StopReason.ANSWER, text_of(ai), new, dict(totals))
            pending = list(ai.tool_calls)

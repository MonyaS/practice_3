from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass

from langchain_core.tools import BaseTool
from pydantic import BaseModel, ValidationError

import config
from apps.ai_agent.guardrails import count_pii, mask_pii, sanitize_tool_result
from apps.ai_agent.sql_service import add_side_effect, get_side_effect
from apps.ai_agent.trace import Tracer
from apps.general.async_bridge import call_async
from apps.general.metrics import GUARDRAIL_BLOCKS

log = logging.getLogger(__name__)

# ponytail: one shared pool; a tool call that outlives its timeout keeps its thread until it returns.
# Upgrade path: per-tool process isolation if hung tools ever pile up.
POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="tool")

# Order matters when several faults are enabled: the first one present wins.
FAULT_ORDER = ("403", "timeout", "503", "429", "schema")

KIND_OK = "ok"
KIND_ERROR = "error"  # text goes back to the model, the loop continues
KIND_FORBIDDEN = "forbidden"  # 403: no retry, no workaround, the model explains
KIND_TIMEOUT = (
    "timeout"  # transient, retries exhausted -> loop stops (stop_reason=timeout)
)
KIND_UNAVAILABLE = (
    "unavailable"  # 503/429, retries exhausted -> loop stops (stop_reason=error)
)
KIND_NEEDS_CONFIRMATION = "needs_confirmation"
KIND_DECLINED = "declined"
STOPPING_KINDS = (KIND_TIMEOUT, KIND_UNAVAILABLE)
# A tool that did not deliver its data: such a run may still end "completed" with a "can't find" text.
FAILURE_KINDS = (KIND_ERROR, KIND_FORBIDDEN, KIND_TIMEOUT, KIND_UNAVAILABLE)
REPLAY_MARK = "[already performed earlier, not repeated] "


class ToolTimeout(Exception):
    pass


class TransientError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(f"transient error {code}")
        self.code = code


class ForbiddenError(Exception):
    pass


@dataclass
class ToolOutcome:
    kind: str
    text: str
    attempts: int = 1
    fault: str | None = None
    cached: bool = False
    idempotency_key: str | None = None

    @property
    def ok(self) -> bool:
        return self.kind == KIND_OK


def canonical_json(value) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
    )


def idempotency_key(thread_id: str, tool: str, args: dict) -> str:
    """sha256(thread_id + tool + canonical_json(args)) - computed by us, not trusted from the model."""
    return hashlib.sha256(
        f"{thread_id}{tool}{canonical_json(args)}".encode()
    ).hexdigest()


def is_side_effect(tool: BaseTool) -> bool:
    # A tool is read-only unless its metadata says {"side_effect": True}. MCP tools get that flag from
    # McpClient.make_sync_tool (fail-safe: everything without readOnlyHint=True is side-effecting).
    return bool((tool.metadata or {}).get("side_effect"))


def validate_args(tool: BaseTool, args: dict) -> str | None:
    """Error text for the model, or None when the arguments are acceptable."""
    schema = tool.args_schema
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        try:
            schema.model_validate(args)
        except ValidationError as e:
            return "; ".join(
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                for err in e.errors()
            )
        return None
    if isinstance(
        schema, dict
    ):  # JSON schema (MCP tools): the server validates types, we check required keys
        missing = [k for k in schema.get("required", []) if k not in args]
        if missing:
            return f"missing required arguments: {missing}"
    return None


def normalize_result(raw, tool: BaseTool) -> str | None:
    """Response contract: a non-empty string (JSON text is checked against metadata['response_model'])."""
    if isinstance(raw, tuple) and raw:  # (content, artifact)
        raw = raw[0]
    if isinstance(raw, list):
        raw = "\n".join(
            b.get("text", "") if isinstance(b, dict) else str(b) for b in raw
        )
    if raw is None:
        return None
    if not isinstance(raw, str):
        raw = json.dumps(raw, ensure_ascii=False, default=str)
    if not raw.strip():
        return None
    model = (tool.metadata or {}).get("response_model")
    if model:
        try:
            model.model_validate_json(raw)
        except ValidationError:
            return None
    return raw


def classify(exc: Exception) -> Exception:
    """Map real-world failures onto timeout / transient / forbidden; anything else stays as is."""
    if isinstance(exc, (ToolTimeout, TransientError, ForbiddenError)):
        return exc
    if isinstance(exc, TimeoutError):
        return ToolTimeout(str(exc))
    status = getattr(getattr(exc, "response", None), "status_code", None) or getattr(
        exc, "status_code", None
    )
    if status == 403:
        return ForbiddenError(str(exc))
    if status in (429, 503):
        return TransientError(str(status))
    return exc


class ToolLayer:
    """Everything between the model's tool call and the real tool: validation, FAULTS, retry, confirmation gate."""

    def __init__(
        self,
        tools: list[BaseTool],
        thread_id: str,
        tracer: Tracer | None = None,
        faults: list[str] | None = None,
        timeout_s: float | None = None,
        backoff: list[float] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self.tools = {t.name: t for t in tools}
        self.thread_id = thread_id
        self.tracer = tracer
        self.faults = list(config.FAULTS if faults is None else faults)
        self.timeout_s = config.TOOL_TIMEOUT_S if timeout_s is None else timeout_s
        self.backoff = list(config.TOOL_RETRY_BACKOFF if backoff is None else backoff)
        self.sleep = sleep
        # The app's event loop: the idempotency log is async, this class runs in a worker thread.
        self.loop = loop
        self.failed = False  # at least one tool of this run did not deliver its data

    def key_for(self, name: str, args: dict) -> str:
        return idempotency_key(self.thread_id, name, args)

    def needs_confirmation(self, name: str) -> bool:
        tool = self.tools.get(name)
        return tool is not None and is_side_effect(tool)

    def execute(self, call: dict, approved: bool | None = None) -> ToolOutcome:
        name, args = call["name"], call.get("args") or {}
        tool = self.tools.get(name)
        if not tool:
            outcome = ToolOutcome(
                KIND_ERROR,
                f"Unknown tool '{name}'. Available tools: {sorted(self.tools)}.",
            )
        elif error := validate_args(tool, args):
            outcome = ToolOutcome(
                KIND_ERROR,
                f"Invalid arguments for '{name}': {error}. Ask the user for missing values; do not guess them.",
            )
        elif is_side_effect(tool):
            outcome = self.run_side_effect(tool, args, approved)
        else:
            outcome = self.run_read_only(tool, args)

        if outcome.kind in FAILURE_KINDS:
            self.failed = True

        if outcome.kind != KIND_NEEDS_CONFIRMATION and outcome.text:
            outcome.text = self.apply_guardrails(outcome.text)

        if self.tracer and outcome.kind != KIND_NEEDS_CONFIRMATION:
            self.tracer.event(
                "tool_call",
                tool=name,
                args=args,
                result=outcome.text,
                ok=outcome.ok,
                kind=outcome.kind,
                attempts=outcome.attempts,
                fault=outcome.fault,
                cached=outcome.cached,
                error=None if outcome.ok else outcome.text,
            )
        return outcome

    @staticmethod
    def apply_guardrails(text: str) -> str:
        """Once per outcome, before the tracer and the model: injected instructions out, PII masked."""
        clean = sanitize_tool_result(text)
        if clean != text:
            GUARDRAIL_BLOCKS.labels("tool_injection").inc()
        pii = count_pii(clean)
        if pii:
            GUARDRAIL_BLOCKS.labels("pii_masked").inc(pii)
        return mask_pii(clean)

    def fault(self) -> str | None:
        return next((f for f in FAULT_ORDER if f in self.faults), None)

    def call_once(self, tool: BaseTool, args: dict, fault: str | None):
        """One real attempt with the injected fault, the timeout and error classification applied."""
        if fault == "timeout":
            raise ToolTimeout("injected timeout")
        if fault in ("503", "429"):
            raise TransientError(fault)
        if fault == "403":
            raise ForbiddenError("injected 403")
        if fault == "schema":
            return None  # what a broken server answer looks like; the contract check must catch it
        future = POOL.submit(tool.invoke, args)
        try:
            return future.result(timeout=self.timeout_s)
        except FutureTimeout:
            raise ToolTimeout(f"tool '{tool.name}' exceeded {self.timeout_s}s")
        except Exception as e:  # noqa: BLE001
            raise classify(e)

    def finish_raw(
        self, tool: BaseTool, raw, attempts: int, fault: str | None
    ) -> ToolOutcome:
        text = normalize_result(raw, tool)
        if text is None:
            log.error(  # never the raw payload: it may carry PII
                "Tool '%s' broke the response contract (fault=%s, got %s)",
                tool.name,
                fault,
                type(raw).__name__,
            )
            return ToolOutcome(
                KIND_ERROR,
                f"Tool '{tool.name}' returned an invalid response. Treat its data as unavailable; do not invent it.",
                attempts,
                fault,
            )
        return ToolOutcome(KIND_OK, text, attempts, fault)

    def run_read_only(self, tool: BaseTool, args: dict) -> ToolOutcome:
        fault = self.fault()
        for attempts, delay in enumerate([*self.backoff, None], start=1):
            try:
                return self.finish_raw(
                    tool, self.call_once(tool, args, fault), attempts, fault
                )
            except ForbiddenError:
                return ToolOutcome(
                    KIND_FORBIDDEN,
                    f"Access to '{tool.name}' is forbidden (403). Do not retry and do not look for a workaround; "
                    "tell the user that you have no access.",
                    attempts,
                    fault,
                )
            except (ToolTimeout, TransientError) as e:
                if delay is None:
                    kind = (
                        KIND_TIMEOUT if isinstance(e, ToolTimeout) else KIND_UNAVAILABLE
                    )
                    return ToolOutcome(
                        kind,
                        f"Сервіс недоступний: інструмент '{tool.name}' не відповів після {attempts} спроб.",
                        attempts,
                        fault,
                    )
                log.warning(
                    "Tool '%s' attempt %s failed (%s), retry in %ss",
                    tool.name,
                    attempts,
                    e,
                    delay,
                )
                self.sleep(delay)
            except Exception as e:  # noqa: BLE001
                return ToolOutcome(
                    KIND_ERROR, f"Tool '{tool.name}' failed: {e}", attempts, fault
                )
        raise AssertionError("unreachable")

    def run_side_effect(
        self, tool: BaseTool, args: dict, approved: bool | None
    ) -> ToolOutcome:
        key = self.key_for(tool.name, args)
        done = call_async(get_side_effect(key), self.loop)
        if (
            done
        ):  # already executed (duplicate call or repeated confirm): never run twice
            return self.replay(done.result, key)
        if approved is None:
            return ToolOutcome(KIND_NEEDS_CONFIRMATION, "", idempotency_key=key)
        if not approved:
            return ToolOutcome(
                KIND_DECLINED,
                f"The user declined '{tool.name}'. The action was NOT performed; do not try it again.",
                idempotency_key=key,
            )

        fault = self.fault()
        copies = 2 if "dup" in self.faults else 1  # dup: the same call arrives twice
        first: ToolOutcome | None = None
        for _ in range(copies):
            outcome = self.execute_side_effect_once(tool, args, key, fault)
            first = first or outcome
        assert first is not None
        return first

    @staticmethod
    def replay(result: str | None, key: str) -> ToolOutcome:
        """The key has no run scope, so a cached answer may come from an earlier run: tell the model."""
        return ToolOutcome(
            KIND_OK,
            f"{REPLAY_MARK}{result}",
            cached=True,
            idempotency_key=key,
        )

    def execute_side_effect_once(
        self, tool: BaseTool, args: dict, key: str, fault: str | None
    ) -> ToolOutcome:
        done = call_async(get_side_effect(key), self.loop)
        if done:
            return self.replay(done.result, key)
        try:
            outcome = self.finish_raw(tool, self.call_once(tool, args, fault), 1, fault)
        except ForbiddenError:
            return ToolOutcome(
                KIND_FORBIDDEN,
                f"Access to '{tool.name}' is forbidden (403). Do not retry and do not look for a workaround; "
                "tell the user that you have no access.",
                1,
                fault,
                idempotency_key=key,
            )
        except (ToolTimeout, TransientError) as e:
            # No retry for side effects: the action may or may not have happened.
            kind = KIND_TIMEOUT if isinstance(e, ToolTimeout) else KIND_UNAVAILABLE
            return ToolOutcome(
                kind,
                f"Результат дії '{tool.name}' невідомий: сервіс не відповів. Не повторюй її автоматично; "
                "повідом користувача.",
                1,
                fault,
                idempotency_key=key,
            )
        except Exception as e:  # noqa: BLE001
            return ToolOutcome(
                KIND_ERROR,
                f"Tool '{tool.name}' failed: {e}",
                1,
                fault,
                idempotency_key=key,
            )
        outcome.idempotency_key = key
        if outcome.ok:
            call_async(
                add_side_effect(key, self.thread_id, tool.name, args, outcome.text),
                self.loop,
            )
        return outcome

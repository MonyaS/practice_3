"""Regression tests for the HW4 review: budget charge on a cancelled request, price-missing alert,
no caching of runs with a failed tool."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from types import SimpleNamespace

from helpers import answer, make_assistant, scripted, tool_call
from langchain_core.tools import StructuredTool

import config
from apps.ai_agent.tools.debug_middleware import calculate_cost
from apps.general import budget
from apps.general.metrics import PRICE_MISSING
from apps.runs import chat
from apps.runs.cache import is_cacheable_result
from apps.runs.limits import charge_run


# --- 2. the budget is charged even when the waiting request is cancelled (SSE disconnect) ---
def test_budget_is_charged_when_the_request_is_cancelled(redis, monkeypatch):
    assistant = SimpleNamespace(assistant_id="asst_x", daily_budget_usd=10.0)
    body = {
        "id": "run_1",
        "status": "failed",
        "usage": {"total_tokens": 10, "cost_usd": 2.0},
    }

    async def noop_event(*args: object, **kwargs: object) -> None:
        return None

    async def scenario() -> float | None:
        gate = asyncio.Event()

        class SlowAgent:
            tool_failed = False

            def __init__(self, run_obj: object) -> None:
                pass

            async def invoke(self) -> tuple[dict, int]:
                await gate.wait()
                return body, 200

        monkeypatch.setattr(chat, "LLMAgent", SlowAgent)
        trace = SimpleNamespace(event=noop_event)
        request = asyncio.ensure_future(
            chat.execute(redis, assistant, SimpleNamespace(usage={}), trace)
        )
        await asyncio.sleep(0.01)
        request.cancel()  # Starlette cancels the streaming task on client disconnect
        gate.set()  # the model call finishes after the cancel
        await asyncio.gather(*chat.RUN_TASKS)
        assert request.cancelled()
        return await budget.used_ratio(redis, assistant, datetime.now(UTC))

    assert asyncio.run(scenario()) == 0.2


# --- 3. no price => loud, not silent ---
def test_missing_price_is_counted_and_logged(caplog):
    before = PRICE_MISSING.labels("no-such-model")._value.get()
    with caplog.at_level(logging.ERROR):
        cost = calculate_cost("no-such-model", 100, 10, prices={})
    assert cost["total_cost"] == 0
    assert PRICE_MISSING.labels("no-such-model")._value.get() == before + 1
    assert "no-such-model" in caplog.text


def test_gemini_fallback_has_a_default_price():
    assert calculate_cost(config.FALLBACK_MODEL, 1_000_000, 0)["total_cost"] > 0


def test_unpriced_run_with_usd_budget_logs_an_error(redis, caplog):
    assistant = SimpleNamespace(assistant_id="asst_x", daily_budget_usd=5.0)
    usage = {"total_tokens": 50, "cost_usd": 0}
    result = ({"id": "run_1", "model": "mystery", "usage": usage}, 200)
    with caplog.at_level(logging.ERROR):
        asyncio.run(charge_run(redis, assistant, result, {}))
    assert "MODEL_PRICES" in caplog.text and "mystery" in caplog.text


# --- 4. a run with a failed tool is never cached ---
def test_failed_tool_blocks_caching():
    assert is_cacheable_result("completed", set(), tool_failed=False)
    assert not is_cacheable_result("completed", set(), tool_failed=True)


def test_run_with_failed_tool_is_not_cached(client, auth, agent_env):
    def lookup(query: str) -> str:
        """Always fails."""
        raise RuntimeError("backend down")

    agent_env.tools = [
        StructuredTool.from_function(
            lookup, name="search_in_knowledge_base", description="x"
        )
    ]
    agent_env.model = scripted(
        tool_call("search_in_knowledge_base", {"query": "x"}),
        answer("не можу знайти"),
        tool_call("search_in_knowledge_base", {"query": "x"}),
        answer("не можу знайти (2)"),
    )
    assistant_id = make_assistant(client, auth)
    request = {
        "assistant_id": assistant_id,
        "thread": {"messages": [{"role": "user", "content": "q"}]},
    }
    first = client.post("/threads/runs", headers=auth, json=request)
    assert first.status_code == 200 and first.json()["status"] == "completed"
    assert (
        "cached" not in client.post("/threads/runs", headers=auth, json=request).json()
    )

from __future__ import annotations

import os
import time

from helpers import (
    Counter,
    answer,
    make_assistant,
    make_thread,
    read_tool,
    run_agent,
    scripted,
    tool_call,
)
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool

import config
from apps.ai_agent.agent_loop import AgentLoop, StopReason, dangling_tool_calls
from apps.ai_agent.tool_layer import ToolLayer
from apps.ai_agent.trace import Tracer, read_trace


def make_loop(model, tools=None, tmp_path=None, **limits):
    tracer = Tracer("run_test", str(tmp_path))
    layer = ToolLayer(
        tools or [],
        "thread_1",
        tracer,
        faults=[],
        backoff=[0, 0, 0],
        sleep=lambda s: None,
    )
    return AgentLoop(model, layer, tracer, model_name="fake", **limits), tracer


def start(text="hi"):
    return [SystemMessage(content="sys"), HumanMessage(content=text)]


def test_answer_without_tool(tmp_path):
    loop, _ = make_loop(scripted(answer("hello")), tmp_path=tmp_path)
    result = loop.run(start())
    assert result.stop_reason == StopReason.ANSWER and result.run_status == "completed"
    assert result.text == "hello"


def test_tool_result_goes_back_to_the_model(tmp_path):
    counter = Counter()
    model = scripted(tool_call("lookup", {"query": "q"}), answer("it is 42"))
    loop, _ = make_loop(model, [read_tool(counter)], tmp_path)
    result = loop.run(start())
    assert counter.calls == 1 and result.text == "it is 42"
    assert any(
        isinstance(m, ToolMessage) and m.content == "42" for m in result.new_messages
    )


def test_not_found_in_corpus_is_dont_know_within_max_steps(tmp_path):
    model = scripted(tool_call("lookup", {"query": "x"}), answer("I don't know"))
    loop, _ = make_loop(model, [read_tool(reply="no results")], tmp_path, max_steps=8)
    result = loop.run(start())
    assert result.stop_reason == StopReason.ANSWER and result.usage["steps"] <= 8


def test_looping_model_stops_with_max_steps(tmp_path):
    model = scripted(
        *[tool_call("lookup", {"query": "x"}, call_id=f"c{i}") for i in range(10)]
    )
    loop, _ = make_loop(model, [read_tool()], tmp_path, max_steps=3)
    result = loop.run(start())
    assert (
        result.stop_reason == StopReason.MAX_STEPS and result.run_status == "incomplete"
    )
    assert result.usage["steps"] == 3
    assert not dangling_tool_calls(start() + result.new_messages)


def test_budget_exceeded_gives_budget_and_partial_result(tmp_path):
    model = scripted(
        tool_call("lookup", {"query": "x"}, tokens=60), answer("never reached")
    )
    loop, _ = make_loop(model, [read_tool()], tmp_path, max_tokens=50)
    result = loop.run(start())
    assert result.stop_reason == StopReason.BUDGET
    assert result.new_messages[-1].content.startswith("Не вдалося")
    assert any(
        isinstance(m, ToolMessage) for m in result.new_messages
    )  # the work done so far is kept


def test_slow_tool_is_timeout(tmp_path):
    def slow(query: str) -> str:
        """Slow."""
        time.sleep(0.5)
        return "late"

    tool = StructuredTool.from_function(slow, name="lookup", description="Slow.")
    tracer = Tracer("run_slow", str(tmp_path))
    layer = ToolLayer(
        [tool], "t", tracer, faults=[], timeout_s=0.05, backoff=[], sleep=lambda s: None
    )
    loop = AgentLoop(
        scripted(tool_call("lookup", {"query": "x"}), answer("x")), layer, tracer
    )
    result = loop.run(start())
    assert (
        result.stop_reason == StopReason.TIMEOUT and result.run_status == "incomplete"
    )


def test_invalid_arguments_and_tool_exception_go_to_the_model(tmp_path):
    def boom(query: str) -> str:
        """Fails."""
        raise RuntimeError("db is down")

    tool = StructuredTool.from_function(boom, name="lookup", description="Fails.")
    model = scripted(
        tool_call("lookup", {}, "a"),
        tool_call("lookup", {"query": "x"}, "b"),
        answer("sorry"),
    )
    loop, _ = make_loop(model, [tool], tmp_path)
    result = loop.run(start())
    tool_texts = [m.content for m in result.new_messages if isinstance(m, ToolMessage)]
    assert "Invalid arguments" in tool_texts[0] and "db is down" in tool_texts[1]
    assert result.stop_reason == StopReason.ANSWER  # the loop stayed alive


def test_last_user_message_reaches_the_model_exactly_once(tmp_path):
    model = scripted(answer("ok"))
    loop, _ = make_loop(model, tmp_path=tmp_path)
    loop.run(
        [
            SystemMessage(content="sys"),
            HumanMessage(content="old"),
            HumanMessage(content="LAST"),
        ]
    )
    sent = model.seen[0]
    assert [m.content for m in sent].count("LAST") == 1


def test_model_exception_is_fail(tmp_path):
    class Broken:
        def invoke(self, messages):
            raise RuntimeError("provider down")

    loop, _ = make_loop(Broken(), tmp_path=tmp_path)
    result = loop.run(start())
    assert result.run_status == "fail" and result.error == "provider down"


def test_every_stop_reason_leaves_a_valid_trace(tmp_path):
    cases = {
        StopReason.ANSWER: lambda: make_loop(
            scripted(answer("a")), tmp_path=tmp_path / "a"
        ),
        StopReason.MAX_STEPS: lambda: make_loop(
            scripted(
                tool_call("lookup", {"query": "x"}),
                tool_call("lookup", {"query": "x"}, "c2"),
            ),
            [read_tool()],
            tmp_path / "m",
            max_steps=1,
        ),
        StopReason.BUDGET: lambda: make_loop(
            scripted(tool_call("lookup", {"query": "x"}, tokens=99)),
            [read_tool()],
            tmp_path / "b",
            max_tokens=50,
        ),
    }
    for reason, build in cases.items():
        loop, tracer = build()
        result = loop.run(start())
        assert result.stop_reason == reason
        events = read_trace(tracer.path)
        end = events[-1]
        assert end["type"] == "run_end" and end["stop_reason"] == reason.value
        assert {"input_tokens", "output_tokens", "cost_usd", "steps"} <= set(end)
        assert events[0]["type"] == "run_start"


def test_mcp_down_degrades_to_a_run_without_mcp_tools(
    client, auth, agent_env, monkeypatch
):
    import apps.ai_agent.ai_agent_class as agent_module

    def down(assistant):
        raise ConnectionError("mcp is down")

    monkeypatch.setattr(agent_module, "get_tools_for_assistant", down)
    agent_env.model = scripted(answer("I can still talk."))
    thread_id = make_thread(client, auth)
    response = run_agent(client, auth, thread_id, make_assistant(client, auth, ["x"]))
    run = response.get_json()
    assert response.status_code == 200 and run["status"] == "completed"
    events = read_trace(os.path.join(config.TRACE_DIR, f"{run['id']}.jsonl"))
    assert [e["error"] for e in events if e["type"] == "mcp_unavailable"] == [
        "mcp is down"
    ]

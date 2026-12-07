from __future__ import annotations

from helpers import Counter, answer, read_tool, scripted, side_effect_tool, tool_call
from langchain_core.messages import HumanMessage, SystemMessage

from apps.ai_agent.agent_loop import AgentLoop, StopReason
from apps.ai_agent.tool_layer import ToolLayer
from apps.ai_agent.trace import Tracer, read_trace


def layer_for(tools, faults, tmp_path, sleeps=None, thread_id="t1"):
    sleeps = sleeps if sleeps is not None else []
    tracer = Tracer("run_faults", str(tmp_path))
    return ToolLayer(
        tools, thread_id, tracer, faults=faults, backoff=[1, 2, 4], sleep=sleeps.append
    ), tracer


def call(name="lookup", args=None, call_id="c1"):
    return {
        "name": name,
        "args": args if args is not None else {"query": "q"},
        "id": call_id,
    }


def test_timeout_read_only_retries_with_backoff_then_service_unavailable(tmp_path):
    counter, sleeps = Counter(), []
    layer, _ = layer_for([read_tool(counter)], ["timeout"], tmp_path, sleeps)
    outcome = layer.execute(call())
    assert sleeps == [1, 2, 4] and outcome.attempts == 4 and outcome.kind == "timeout"
    assert (
        "недоступний" in outcome.text and counter.calls == 0
    )  # no invented answer, real tool never reached


def test_503_and_429_behave_the_same(tmp_path):
    for fault in ("503", "429"):
        sleeps = []
        layer, _ = layer_for([read_tool()], [fault], tmp_path, sleeps)
        outcome = layer.execute(call())
        assert sleeps == [1, 2, 4] and outcome.kind == "unavailable"


def test_loop_stops_cleanly_when_service_is_unavailable(tmp_path):
    layer, tracer = layer_for([read_tool()], ["503"], tmp_path)
    loop = AgentLoop(
        scripted(tool_call("lookup", {"query": "x"}), answer("invented")), layer, tracer
    )
    result = loop.run([SystemMessage(content="s"), HumanMessage(content="q")])
    assert result.stop_reason == StopReason.ERROR and "invented" not in result.text


def test_schema_fault_is_an_error_not_none(tmp_path):
    layer, tracer = layer_for([read_tool()], ["schema"], tmp_path)
    outcome = layer.execute(call())
    assert outcome.kind == "error" and "invalid response" in outcome.text
    trace = read_trace(tracer.path)
    assert (
        trace[-1]["type"] == "tool_call"
        and trace[-1]["ok"] is False
        and trace[-1]["error"]
    )


def test_403_is_not_retried(tmp_path):
    sleeps = []
    layer, _ = layer_for([read_tool()], ["403"], tmp_path, sleeps)
    outcome = layer.execute(call())
    assert outcome.kind == "forbidden" and outcome.attempts == 1 and sleeps == []
    assert "workaround" in outcome.text


def test_dup_side_effect_runs_once(tmp_path):
    counter = Counter()
    layer, _ = layer_for([side_effect_tool(counter)], ["dup"], tmp_path)
    outcome = layer.execute(
        call("send_money", {"to": "bob", "amount": 5}), approved=True
    )
    assert outcome.ok and counter.calls == 1


def test_side_effect_timeout_is_not_retried_and_not_logged(tmp_path):
    counter, sleeps = Counter(), []
    layer, _ = layer_for([side_effect_tool(counter)], ["timeout"], tmp_path, sleeps)
    outcome = layer.execute(
        call("send_money", {"to": "bob", "amount": 5}), approved=True
    )
    assert outcome.kind == "timeout" and outcome.attempts == 1 and sleeps == []
    assert "невідомий" in outcome.text
    # nothing was recorded, so a later confirmed retry is still possible
    layer_ok, _ = layer_for([side_effect_tool(counter)], [], tmp_path)
    assert layer_ok.execute(
        call("send_money", {"to": "bob", "amount": 5}), approved=True
    ).ok
    assert counter.calls == 1


def test_cached_side_effect_answer_is_marked_as_a_replay(tmp_path):
    counter = Counter()
    layer, _ = layer_for([side_effect_tool(counter)], [], tmp_path)
    args = {"to": "bob", "amount": 5}
    first = layer.execute(call("send_money", args), approved=True)
    again = layer.execute(call("send_money", args), approved=True)
    assert first.text == "sent 5 to bob" and not first.cached
    assert again.cached and again.text.startswith("[already performed earlier")
    assert again.text.endswith("sent 5 to bob") and counter.calls == 1


class StubMcpTool:
    """Shaped like what langchain-mcp-adapters returns: JSON-schema args, annotations flattened into metadata."""

    name = "delete_everything"
    description = "Maybe mutating."

    def __init__(self, metadata):
        self.args_schema = {"type": "object", "properties": {}}
        self.metadata = metadata

    async def ainvoke(self, kwargs):
        return "done"


def test_mcp_tool_without_read_only_hint_requires_confirmation(tmp_path):
    from apps.ai_agent.mcp_client import McpClient

    mcp = McpClient(url="http://unused")
    for metadata, expected in (
        (None, True),  # no annotations at all: unknown -> gated
        ({"title": "x"}, True),  # annotations without the hint
        ({"readOnlyHint": None}, True),
        ({"readOnlyHint": False}, True),
        ({"readOnlyHint": True}, False),  # the only way to skip the gate
    ):
        tool = mcp.make_sync_tool(StubMcpTool(metadata))
        layer, _ = layer_for([tool], [], tmp_path)
        assert layer.needs_confirmation("delete_everything") is expected, metadata
        if expected:
            outcome = layer.execute(call("delete_everything", {}))
            assert outcome.kind == "needs_confirmation"

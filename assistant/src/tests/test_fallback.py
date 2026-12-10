from __future__ import annotations

from helpers import answer, scripted
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables.fallbacks import RunnableWithFallbacks

import config
from apps.ai_agent import chat_model
from apps.ai_agent.agent_loop import AgentLoop, StopReason
from apps.ai_agent.chat_model import AlwaysDown, build_chat_model, with_fallback
from apps.ai_agent.tool_layer import ToolLayer
from apps.ai_agent.tools.debug_middleware import pricing_model
from apps.ai_agent.trace import Tracer


def make_loop(model, tmp_path, name="gpt-4o-mini"):
    tracer = Tracer("run_fb", str(tmp_path))
    return AgentLoop(
        model, ToolLayer([], "t", tracer, faults=[]), tracer, model_name=name
    )


def start():
    return [SystemMessage(content="sys"), HumanMessage(content="hi")]


def test_primary_down_falls_back_and_answers(tmp_path):
    secondary = scripted(answer("from gemini"))
    model = AlwaysDown().with_fallbacks([secondary])
    result = make_loop(model.bind_tools([]), tmp_path).run(start())
    assert result.stop_reason == StopReason.ANSWER and result.text == "from gemini"


def test_without_fallback_the_primary_failure_is_an_error(tmp_path):
    result = make_loop(AlwaysDown(), tmp_path).run(start())
    assert result.stop_reason == StopReason.ERROR and "llm_down" in (result.error or "")


def test_llm_down_fault_wraps_the_primary(monkeypatch):
    monkeypatch.setattr(config, "FAULTS", ["llm_down"])
    monkeypatch.setattr(config, "FALLBACK_MODEL", "gemini-x")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "key")
    secondary = scripted(answer("backup"))
    real = chat_model.build_chat_model

    def fake_build(provider, model, *a, **k):
        return secondary if provider == "gemini" else real(provider, model, *a, **k)

    monkeypatch.setattr(chat_model, "build_chat_model", fake_build)
    model = fake_build("openai", "gpt-4o-mini")
    assert isinstance(model, RunnableWithFallbacks)
    assert model.bind_tools([]).invoke(start()).content == "backup"


def test_fallback_is_off_without_key_or_for_a_gemini_primary(monkeypatch):
    primary = AlwaysDown()
    monkeypatch.setattr(config, "FALLBACK_MODEL", "gemini-x")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    assert with_fallback(primary, "openai") is primary
    monkeypatch.setattr(config, "GEMINI_API_KEY", "key")
    assert with_fallback(primary, "gemini") is primary
    monkeypatch.setattr(config, "FALLBACK_MODEL", "")
    assert with_fallback(primary, "openai") is primary


def test_build_chat_model_without_faults_or_key_is_unchanged(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-x")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    assert not isinstance(
        build_chat_model("openai", "gpt-4o-mini"), (AlwaysDown, RunnableWithFallbacks)
    )


def test_cost_is_priced_by_the_model_that_answered(tmp_path, monkeypatch):
    prices = {
        "gpt-4o-mini": {"input": 1.0, "output": 0.0},
        "gemini-x": {"input": 100.0, "output": 0.0},
    }
    monkeypatch.setattr(config, "MODEL_PRICES", prices)
    reply = AIMessage(
        content="hi",
        usage_metadata={
            "input_tokens": 1_000_000,
            "output_tokens": 0,
            "total_tokens": 1_000_000,
        },
        response_metadata={"model_name": "gemini-x"},
    )
    result = make_loop(scripted(reply), tmp_path).run(start())
    assert result.usage["cost_usd"] == 100.0  # not the primary's 1.0


def test_pricing_model_maps_versioned_names_back(monkeypatch):
    monkeypatch.setattr(
        config, "MODEL_PRICES", {"gpt-4o-mini": {"input": 1}, "gemini-x": {"input": 2}}
    )
    assert pricing_model(None, "gpt-4o-mini") == "gpt-4o-mini"
    assert pricing_model("gpt-4o-mini-2024-07-18", "gpt-4o-mini") == "gpt-4o-mini"
    assert pricing_model("gemini-x", "gpt-4o-mini") == "gemini-x"
    assert pricing_model("gemini-x-001", "gpt-4o-mini") == "gemini-x"
    assert pricing_model("unknown-model", "gpt-4o-mini") == "unknown-model"


def test_pricing_model_longest_prefix_beats_shorter_primary(monkeypatch):
    monkeypatch.setattr(
        config, "MODEL_PRICES", {"gpt-4o": {"input": 16}, "gpt-4o-mini": {"input": 1}}
    )
    assert pricing_model("gpt-4o-mini-2024-07-18", "gpt-4o") == "gpt-4o-mini"

"""Unit tests for apps/ai_agent/tools/neuro_usage_logger.py.

Covers the direct-Gemini usage logger (STEP-5697): correct LogRequest assembly
(real model name, tokens, project_id, prompt/response truncation) and that an
exception from NeuroService.add_logs never escapes the callback.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from apps.ai_agent.tools import neuro_usage_logger
from apps.ai_agent.tools.neuro_usage_logger import (
    MAX_PENDING_PROMPTS,
    MAX_TEXT_LENGTH,
    NeuroUsageLogger,
    _truncate,
)


def _make_logger() -> NeuroUsageLogger:
    return NeuroUsageLogger(
        service="gemini",
        model="gemini-3.1-pro-preview",
        project_id=90,
        config={"assistant_id": "assistant_1", "run_id": "run_1", "thread_id": "thread_1"},
    )


def _make_llm_result(text: str, usage: dict) -> LLMResult:
    message = AIMessage(content=text)
    message.usage_metadata = usage
    generation = ChatGeneration(message=message)
    return LLMResult(generations=[[generation]])


def test_truncate_caps_long_text():
    long_text = "a" * (MAX_TEXT_LENGTH + 500)
    result = _truncate(long_text)
    assert result.startswith("a" * MAX_TEXT_LENGTH)
    assert result.endswith("[truncated]")
    assert len(result) < len(long_text)


def test_truncate_keeps_short_text():
    assert _truncate("short") == "short"


def test_on_llm_end_builds_log_request():
    captured = {}

    def fake_dispatch(request):
        captured["request"] = request

    logger = _make_logger()
    with patch.object(logger, "_dispatch", side_effect=fake_dispatch):
        run_id = "abc-123"
        logger.on_chat_model_start(
            {}, [[HumanMessage(content="hello prompt")]], run_id=run_id
        )
        usage = {
            "input_tokens": 100,
            "output_tokens": 40,
            "total_tokens": 140,
            "input_token_details": {"cache_read": 10},
        }
        response = _make_llm_result("model answer", usage)
        logger.on_llm_end(response, run_id=run_id)

    request = captured["request"]
    assert request.service == "gemini"
    assert request.model == "gemini-3.1-pro-preview"
    assert request.project_id == 90
    assert request.status == "success"
    assert request.input_tokens == 100
    assert request.output_tokens == 40
    assert request.tokens == 140
    # Direct Google call never uses the neuro gateway cache, regardless of
    # Google-side prompt caching reported in usage.input_token_details.
    assert request.use_cache is False
    assert request.prompt == "hello prompt"
    assert request.response == "model answer"
    assert request.config["assistant_id"] == "assistant_1"


def test_on_llm_end_truncates_prompt_and_response():
    captured = {}

    logger = _make_logger()
    long_prompt = "p" * (MAX_TEXT_LENGTH + 100)
    long_answer = "r" * (MAX_TEXT_LENGTH + 100)
    with patch.object(logger, "_dispatch", side_effect=lambda req: captured.setdefault("req", req)):
        run_id = "trunc"
        logger.on_chat_model_start({}, [[HumanMessage(content=long_prompt)]], run_id=run_id)
        response = _make_llm_result(long_answer, {"input_tokens": 1, "output_tokens": 1})
        logger.on_llm_end(response, run_id=run_id)

    request = captured["req"]
    assert request.prompt.endswith("[truncated]")
    assert request.response.endswith("[truncated]")
    assert len(request.prompt) <= MAX_TEXT_LENGTH + len("... [truncated]")


def test_on_llm_error_builds_fail_request():
    captured = {}
    logger = _make_logger()
    with patch.object(logger, "_dispatch", side_effect=lambda req: captured.setdefault("req", req)):
        logger.on_llm_error(RuntimeError("boom"), run_id="err")

    request = captured["req"]
    assert request.status == "fail"
    assert request.model == "gemini-3.1-pro-preview"
    assert "boom" in request.response


def test_on_llm_end_never_raises_into_langchain():
    """The callback runs inside langchain's callback manager: anything raised here
    would surface on the user's request path. Worst case we lose one record."""
    logger = _make_logger()
    result = _make_llm_result("out", {"input_tokens": 1, "output_tokens": 1})

    # Thread exhaustion on dispatch.
    with patch.object(logger, "_dispatch", side_effect=RuntimeError("can't start new thread")):
        logger.on_llm_end(result, run_id="r1")

    # Response text extraction blowing up on an unexpected content shape.
    # Patched explicitly: a bare SimpleNamespace response would NOT raise
    # (usage falls back to {}, content to ""), so it would not exercise the guard.
    with patch.object(neuro_usage_logger, "_generations_to_text", side_effect=TypeError("bad content")), \
            patch.object(logger, "_dispatch"):
        logger.on_llm_end(result, run_id="r2")

    # usage_metadata that is not dict-like → usage.get() raises AttributeError,
    # and it does so past the inner try (which only guards the extraction).
    # Built as a plain object rather than by assigning onto AIMessage: that is a
    # Pydantic model, so a direct assignment could fail validation and break the
    # test during setup instead of exercising the guard.
    weird = SimpleNamespace(
        generations=[[SimpleNamespace(message=SimpleNamespace(usage_metadata=object(), content="out"))]]
    )
    with patch.object(logger, "_dispatch"):
        logger.on_llm_end(weird, run_id="r3")


def test_on_llm_error_never_raises_into_langchain():
    logger = _make_logger()
    with patch.object(logger, "_dispatch", side_effect=RuntimeError("thread limit")):
        logger.on_llm_error(RuntimeError("boom"), run_id="e")


def test_send_swallows_add_logs_exception():
    logger = _make_logger()
    failing_service = MagicMock()
    failing_service.add_logs.side_effect = ValueError("neuro down")

    # NEURO_HOST/NEURO_TOKEN are Env objects declared without a default, so
    # .get() would depend on the ambient environment — stub them to keep the
    # test deterministic in CI and make sure add_logs is really reached.
    with patch.object(neuro_usage_logger, "NeuroService", return_value=failing_service), \
            patch.object(neuro_usage_logger.NEURO_HOST, "get", return_value="https://neuro.test"), \
            patch.object(neuro_usage_logger.NEURO_TOKEN, "get", return_value="token"):
        # Must not raise despite add_logs blowing up.
        logger._send(SimpleNamespace(service="gemini"))

    failing_service.add_logs.assert_called_once()


def test_empty_run_id_is_not_stored():
    """An empty run_id must not be kept: parallel calls would collide on one key
    and on_llm_end could never pop it, so the entry would leak."""
    logger = _make_logger()
    logger.on_chat_model_start({}, [[HumanMessage(content="orphan prompt")]], run_id="")

    assert logger._prompts == {}


def test_pending_prompts_are_capped():
    """A run whose end-callback never fires must not grow _prompts forever."""
    logger = _make_logger()
    for i in range(MAX_PENDING_PROMPTS + 10):
        logger.on_chat_model_start({}, [[HumanMessage(content=f"p{i}")]], run_id=f"run-{i}")

    assert len(logger._prompts) == MAX_PENDING_PROMPTS
    # Oldest evicted, newest kept.
    assert "run-0" not in logger._prompts
    assert f"run-{MAX_PENDING_PROMPTS + 9}" in logger._prompts


def test_prompt_is_popped_on_llm_end():
    """Normal flow leaves nothing behind."""
    logger = _make_logger()
    with patch.object(logger, "_dispatch"):
        logger.on_chat_model_start({}, [[HumanMessage(content="hi")]], run_id="r1")
        assert "r1" in logger._prompts
        logger.on_llm_end(_make_llm_result("out", {"input_tokens": 1, "output_tokens": 1}), run_id="r1")

    assert logger._prompts == {}


def test_dispatch_runs_send_in_daemon_thread():
    logger = _make_logger()
    request = SimpleNamespace()
    with patch.object(neuro_usage_logger.threading, "Thread") as thread_cls:
        logger._dispatch(request)

    thread_cls.assert_called_once_with(target=logger._send, args=(request,), daemon=True)
    thread_cls.return_value.start.assert_called_once()

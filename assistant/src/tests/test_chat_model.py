from __future__ import annotations

import pytest
from langchain_openai import ChatOpenAI

import config
from apps.ai_agent.chat_model import build_chat_model


@pytest.mark.parametrize("provider", ["openai", "openAi", "OPENAI"])
def test_openai_any_case(provider, monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-from-env")
    assert isinstance(build_chat_model(provider, "gpt-4o-mini"), ChatOpenAI)


def test_unknown_provider_is_explicit_error():
    with pytest.raises(ValueError, match="Unsupported provider"):
        build_chat_model("neuro", "whatever")


def test_key_comes_from_config_only(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-from-env")
    model = build_chat_model("openai", "gpt-4o-mini", max_tokens=100)
    assert model.openai_api_key.get_secret_value() == "sk-from-env"
    assert model.max_retries == config.LLM_MAX_RETRIES
    assert model.max_tokens == 100

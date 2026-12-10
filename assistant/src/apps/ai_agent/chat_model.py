from __future__ import annotations

from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable

import config
from apps.ai_agent.tools.debug_middleware import DebugHandler

# assistant.provider (case-insensitive) -> (init_chat_model provider, api key from config)
PROVIDERS = {
    "openai": ("openai", lambda: config.OPENAI_API_KEY),
    "gemini": ("google_genai", lambda: config.GEMINI_API_KEY),
    "anthropic": ("anthropic", lambda: config.ANTHROPIC_API_KEY),
}


class AlwaysDown(BaseChatModel):
    """The primary provider is down (FAULTS=llm_down): every call fails, so the fallback gets exercised."""

    @property
    def _llm_type(
        self,
    ) -> str:  # langchain's abstract hook: a framework-mandated name, not ours
        return "always-down"

    # The `Runnable` annotation matters: RunnableWithFallbacks only forwards bind_tools() to the fallbacks
    # for methods that are annotated as returning a Runnable.
    def bind_tools(self, tools, **kwargs) -> Runnable:
        return self

    def _generate(
        self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs
    ) -> ChatResult:
        raise ConnectionError(
            "llm_down: the primary LLM provider is unavailable (injected fault)"
        )


def build_chat_model(
    provider: str,
    model: str,
    temperature: float | None = None,
    top_p: float | None = None,
    max_tokens: int | None = None,
) -> BaseChatModel:
    """Chat model for `provider` ("openAi", "OPENAI", "openai" are the same). Unknown provider -> ValueError.

    Retries and the request timeout live in the client (`max_retries`, `timeout`), not in our code.
    Keys come from the environment only; an empty one falls back to the provider's own env variable.
    """
    key = (provider or "").strip().lower()
    if key not in PROVIDERS:
        raise ValueError(
            f"Unsupported provider '{provider}'. Allowed: {sorted(PROVIDERS)}"
        )
    model_provider, api_key = PROVIDERS[key]

    kwargs: dict = {
        "model_provider": model_provider,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "timeout": config.LLM_TIMEOUT_S,
        "max_retries": config.LLM_MAX_RETRIES,
        "callbacks": [DebugHandler(model=model)],
    }
    if top_p is not None:
        kwargs["top_p"] = top_p
    if api_key():
        kwargs["api_key"] = api_key()
    primary = (
        AlwaysDown()
        if "llm_down" in config.FAULTS
        else init_chat_model(model, **kwargs)
    )
    return with_fallback(primary, key)


def with_fallback(primary: BaseChatModel, primary_provider: str) -> BaseChatModel:
    """Gemini behind the primary - only when FALLBACK_MODEL and the Gemini key are set and the primary is not Gemini.

    The agent loop is untouched: RunnableWithFallbacks forwards bind_tools() to both models.
    """
    if (
        not config.FALLBACK_MODEL
        or not config.GEMINI_API_KEY
        or primary_provider == "gemini"
    ):
        return primary
    secondary = build_chat_model("gemini", config.FALLBACK_MODEL)
    return primary.with_fallbacks([secondary])

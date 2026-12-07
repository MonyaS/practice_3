from __future__ import annotations

from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel

import config
from apps.ai_agent.tools.debug_middleware import DebugHandler

# assistant.provider (case-insensitive) -> (init_chat_model provider, api key from config)
PROVIDERS = {
    "openai": ("openai", lambda: config.OPENAI_API_KEY),
    "gemini": ("google_genai", lambda: config.GEMINI_API_KEY),
    "anthropic": ("anthropic", lambda: config.ANTHROPIC_API_KEY),
}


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
    return init_chat_model(model, **kwargs)

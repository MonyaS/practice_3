from __future__ import annotations

import logging

from langchain_core.callbacks import BaseCallbackHandler

import config

log = logging.getLogger(__name__)

PER_MILLION = 1_000_000


def calculate_cost(
    model: str | None,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
    prices: dict | None = None,
) -> dict:
    """Cost of one model call from the price table (USD per 1M tokens, see config.MODEL_PRICES).

    Unknown model -> all zeros: the budget then works by tokens only.
    """
    table = config.MODEL_PRICES if prices is None else prices
    price = table.get(model or "")
    if not price:
        return {
            "input_cost": 0.0,
            "output_cost": 0.0,
            "cache_cost": 0.0,
            "total_cost": 0.0,
            "known": False,
        }

    input_cost = (input_tokens - cached_tokens) * price.get("input", 0.0) / PER_MILLION
    output_cost = output_tokens * price.get("output", 0.0) / PER_MILLION
    cache_cost = (
        cached_tokens * price.get("cache", price.get("input", 0.0)) / PER_MILLION
    )
    return {
        "input_cost": input_cost,
        "output_cost": output_cost,
        "cache_cost": cache_cost,
        "total_cost": input_cost + output_cost + cache_cost,
        "known": True,
    }


def usage_of(message) -> dict:
    """input/output/cached token counts from an AIMessage.usage_metadata (zeros when absent)."""
    usage = getattr(message, "usage_metadata", None) or {}
    return {
        "input_tokens": usage.get("input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "cached_tokens": (usage.get("input_token_details") or {}).get("cache_read", 0),
    }


class DebugHandler(BaseCallbackHandler):
    """Debug log of every LLM call with running token/cost totals. Prices come from config."""

    def __init__(self, model: str | None = None, prices: dict | None = None) -> None:
        self.model = model
        self.prices = prices
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cached_tokens = 0
        self.total_cost = 0.0
        self.total_requests = 0

    def on_llm_start(self, serialized: dict, prompts: list, **kwargs) -> None:
        self.total_requests += 1

    def on_llm_end(self, response, **kwargs) -> None:
        message = response.generations[0][0].message
        usage = usage_of(message)
        cost = calculate_cost(
            self.model,
            usage["input_tokens"],
            usage["output_tokens"],
            usage["cached_tokens"],
            self.prices,
        )

        self.total_input_tokens += usage["input_tokens"] - usage["cached_tokens"]
        self.total_output_tokens += usage["output_tokens"]
        self.total_cached_tokens += usage["cached_tokens"]
        self.total_cost += cost["total_cost"]

        tool_calls = getattr(message, "tool_calls", None) or []
        log.debug(
            "LLM request #%s model=%s tool_calls=%s | totals in=%s cached=%s out=%s cost=$%.6f",
            self.total_requests,
            self.model,
            [c.get("name") for c in tool_calls],
            self.total_input_tokens,
            self.total_cached_tokens,
            self.total_output_tokens,
            self.total_cost,
        )

from __future__ import annotations

import logging

from redis.asyncio import Redis

from apps.general.budget import record_usage, usd_limit_for
from apps.general.metrics import observe_budget

log = logging.getLogger(__name__)

USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "total_tokens",
    "cost_usd",
)


def usage_delta(before: dict | None, after: dict | None) -> dict:
    """What one resume added to a run's cumulative usage."""
    before, after = before or {}, after or {}
    return {f: (after.get(f) or 0) - (before.get(f) or 0) for f in USAGE_FIELDS}


async def charge_run(
    redis: Redis, assistant, result: tuple[dict | list, int], before: dict | None = None
) -> None:
    """Debit the run's cost from the assistant's daily budget and export the used ratio (alert at >=80%)."""
    body = result[0]
    if isinstance(body, dict):
        delta = usage_delta(before, body.get("usage"))
        if (
            delta["total_tokens"] > 0
            and delta["cost_usd"] <= 0
            and usd_limit_for(assistant) > 0
        ):
            # The USD budget cannot see this run: some model that answered has no price.
            log.error(
                "Assistant %s has daily_budget_usd=%s but run %s (%s tokens, model %r) was priced $0: "
                "add the answering model (primary or fallback) to MODEL_PRICES",
                assistant.assistant_id,
                usd_limit_for(assistant),
                body.get("id"),
                delta["total_tokens"],
                body.get("model"),
            )
        ratio = await record_usage(redis, assistant, delta)
        observe_budget(assistant.assistant_id, ratio)

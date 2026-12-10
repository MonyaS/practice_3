from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.responses import JSONResponse
from redis.asyncio import Redis

import config
from apps.general.errors import error_response

KEY_TTL_S = 2 * 24 * 3600


def day_of(now: datetime) -> str:
    return now.strftime("%Y%m%d")


def usd_key(assistant_id: str, now: datetime) -> str:
    return f"budget:{assistant_id}:{day_of(now)}"


def tokens_key(assistant_id: str, now: datetime) -> str:
    return f"budget_tokens:{assistant_id}:{day_of(now)}"


def usd_limit_for(assistant) -> float:
    """The assistant's own daily budget; NULL in the DB means the env default (0 = unlimited)."""
    own = assistant.daily_budget_usd
    return config.DAILY_BUDGET_USD if own is None else own


def seconds_to_midnight(now: datetime) -> int:
    tomorrow = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, int((tomorrow - now).total_seconds()) + 1)


async def used_ratio(
    redis: Redis, assistant, now: datetime | None = None
) -> float | None:
    """Share of today's budget already spent (the larger of the USD and the token ratio); None = unlimited."""
    now = now or datetime.now(UTC)
    ratios: list[float] = []
    usd_limit = usd_limit_for(assistant)
    if usd_limit > 0:
        spent = float(await redis.get(usd_key(assistant.assistant_id, now)) or 0)
        ratios.append(spent / usd_limit)
    if config.DAILY_BUDGET_TOKENS > 0:
        spent = int(await redis.get(tokens_key(assistant.assistant_id, now)) or 0)
        ratios.append(spent / config.DAILY_BUDGET_TOKENS)
    return max(ratios) if ratios else None


async def check_budget(
    redis: Redis, assistant, now: datetime | None = None
) -> JSONResponse | None:
    """Pre-check before a run: 429 `daily_budget_exceeded` (+ Retry-After to UTC midnight) when spent up."""
    now = now or datetime.now(UTC)
    ratio = await used_ratio(redis, assistant, now)
    if ratio is not None and ratio >= 1:
        return error_response(
            "daily_budget_exceeded", 429, {"Retry-After": str(seconds_to_midnight(now))}
        )
    return None


async def record_usage(
    redis: Redis, assistant, usage: dict, now: datetime | None = None
) -> float | None:
    """Charge a finished run to today's budget; returns the new used ratio (None = unlimited).

    The USD counter is used when the model has a price; for an unpriced model the run is charged
    by `total_tokens` against DAILY_BUDGET_TOKENS instead.
    """
    now = now or datetime.now(UTC)
    cost = float(usage.get("cost_usd") or 0)
    tokens = int(usage.get("total_tokens") or 0)
    async with redis.pipeline(transaction=True) as pipe:
        if cost > 0:
            key = usd_key(assistant.assistant_id, now)
            pipe.incrbyfloat(key, cost)
            pipe.expire(key, KEY_TTL_S)
        elif tokens > 0:
            key = tokens_key(assistant.assistant_id, now)
            pipe.incrby(key, tokens)
            pipe.expire(key, KEY_TTL_S)
        else:
            return await used_ratio(redis, assistant, now)
        await pipe.execute()
    return await used_ratio(redis, assistant, now)

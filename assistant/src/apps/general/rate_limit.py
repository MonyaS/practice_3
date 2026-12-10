from __future__ import annotations

import time

from fastapi.responses import JSONResponse
from redis.asyncio import Redis

import config
from apps.general.errors import error_response

WINDOW_S = 60


def limit_for(assistant) -> int:
    """The assistant's own limit; NULL in the DB means the env default."""
    own = assistant.rate_limit_per_min
    return config.RATE_LIMIT_PER_MIN if own is None else own


async def check_rate_limit(
    redis: Redis, assistant, now: float | None = None
) -> JSONResponse | None:
    """Fixed one-minute window per assistant. Returns a ready 429 when the limit is exceeded, else None."""
    limit = limit_for(assistant)
    if limit <= 0:
        return None
    now = time.time() if now is None else now
    window = int(now // WINDOW_S)
    key = f"rl:{assistant.assistant_id}:{window}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, WINDOW_S * 2)
        count, _ = await pipe.execute()
    if count > limit:
        retry_after = max(1, int((window + 1) * WINDOW_S - now) + 1)
        return error_response(
            "rate_limit_exceeded", 429, {"Retry-After": str(retry_after)}
        )
    return None

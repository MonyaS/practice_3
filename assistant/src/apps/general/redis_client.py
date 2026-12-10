from __future__ import annotations

from redis.asyncio import Redis

import config

# One async client per process, opened in the app lifespan (lazily too, so a bare TestClient works).
client: Redis | None = None


def open_redis() -> Redis:
    global client
    if client is None:
        client = Redis.from_url(config.REDIS_URL, decode_responses=True)
    return client


async def close_redis() -> None:
    global client
    if client is not None:
        await client.aclose()
        client = None


def get_redis() -> Redis:
    """FastAPI dependency (and the target of `dependency_overrides` in tests)."""
    return open_redis()

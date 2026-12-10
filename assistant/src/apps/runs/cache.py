from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from redis.asyncio import Redis

import config


def canonical(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
    )


def is_cacheable_request(payload: dict) -> bool:
    """Personal context (a user id => memory facts) is never cached."""
    thread_metadata = (payload.get("thread") or {}).get("metadata") or {}
    return not thread_metadata.get("user_id")


def cache_key(payload: dict, assistant) -> str:
    """sha256(normalized request + assistant + model + hash(prompt texts + tools) + CACHE_VERSION [+ day]).

    The day is in the key because the system prompt carries {current_date}.
    """
    prompts = sorted((p.language or "", p.prompt) for p in assistant.prompts)
    context_hash = hashlib.sha256(
        canonical([prompts, assistant.tools]).encode()
    ).hexdigest()
    raw = canonical(
        [
            payload,
            assistant.assistant_id,
            payload.get("model") or assistant.model,
            context_hash,
            config.CACHE_VERSION,
            datetime.now(UTC).strftime("%Y%m%d"),
        ]
    )
    return "cache:" + hashlib.sha256(raw.encode()).hexdigest()


def is_cacheable_result(
    status: str, tools: set[str], tool_failed: bool = False
) -> bool:
    """Only a finished answer (stop_reason=answer <=> status completed) that used no uncacheable tool
    and had no failed/unavailable tool: a run can end "completed" with a "can't find" text written
    around a tool error or an MCP outage, and caching that would repeat the outage for CACHE_TTL_S.

    Errors, incomplete runs and `requires_action` never get here as "completed".
    """
    return (
        status == "completed"
        and not tool_failed
        and tools <= set(config.CACHEABLE_TOOLS)
    )


async def cache_get(redis: Redis, key: str) -> str | None:
    return await redis.get(key)


async def cache_put(redis: Redis, key: str, answer: str) -> None:
    await redis.set(key, answer, ex=config.CACHE_TTL_S)

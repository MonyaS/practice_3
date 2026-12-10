from __future__ import annotations

import config
from apps.memory.sql_service import get_active_facts, upsert_fact

FACT_SOURCES = ("user", "feedback")
MAX_FACT_CHARS = 500


class Fact:
    @staticmethod
    async def remember(user_id: str, key: str, fact: str, source: str = "user") -> None:
        if source not in FACT_SOURCES:
            raise ValueError(f"source must be one of {FACT_SOURCES}")
        if len(fact) > MAX_FACT_CHARS:
            raise ValueError(
                f"fact is too long ({len(fact)} chars, max {MAX_FACT_CHARS}); shorten it to one sentence"
            )
        await upsert_fact(user_id, key, fact, source, config.FACT_TTL_DAYS)

    @staticmethod
    async def facts_block(user_id: str) -> str:
        """Text block for the system prompt, or '' when the user has no live facts."""
        facts = await get_active_facts(user_id, config.FACTS_IN_PROMPT)
        if not facts:
            return ""
        lines = "\n".join(f"- {f.fact}" for f in facts)
        return (
            "Facts the user told us previously (long-term memory). Use them with judgement; "
            "the user's current message always takes priority if it conflicts with them:\n"
            + lines
        )

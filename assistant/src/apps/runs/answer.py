from __future__ import annotations

import json

from apps.ai_agent.message_codec import TOOL_CALL_TYPE
from apps.messages.sql_service import get_messages_from_filters


async def run_outcome(thread_id: str, run_id: str) -> tuple[str, set[str]]:
    """(final answer text, names of the tools the run executed), read from the run's persisted rows."""
    rows, _ = await get_messages_from_filters(thread_id, run_id=run_id, order="asc")
    answer = ""
    tools: set[str] = set()
    for row in rows:
        if row.role != "assistant":
            continue
        if (row.meta or {}).get(
            "type"
        ) == TOOL_CALL_TYPE:  # ORM row: the column attribute is `meta`
            tools.update(
                c["name"] for c in json.loads(row.content).get("tool_calls", [])
            )
        else:
            answer = row.content
    return answer, tools

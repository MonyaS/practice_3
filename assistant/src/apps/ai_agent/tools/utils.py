from __future__ import annotations

import logging

from langchain_core.tools import BaseTool

from apps.ai_agent.mcp_client import mcp_client
from apps.ai_agent.tools.demo_side_effect import cancel_demo_order_tool
from apps.assistants.assistant_class import Assistant

log = logging.getLogger(__name__)

# Tools implemented inside assistant (not on the MCP server); attached by name from `assistant.tools`.
LOCAL_TOOLS: dict[str, BaseTool] = {cancel_demo_order_tool.name: cancel_demo_order_tool}


def get_local_tools(assistant: Assistant) -> list[BaseTool]:
    return [
        LOCAL_TOOLS[t]
        for t in (assistant.tools or [])
        if isinstance(t, str) and t in LOCAL_TOOLS
    ]


def get_tools_for_assistant(assistant: Assistant) -> list[BaseTool]:
    """MCP tools whose names the assistant lists in `tools`. Unknown names are logged, not fatal."""
    wanted = [
        t
        for t in (assistant.tools or [])
        if isinstance(t, str) and t not in LOCAL_TOOLS
    ]
    if not wanted:
        return []

    available = {tool.name: tool for tool in mcp_client.get_tools()}
    missing = [name for name in wanted if name not in available]
    if missing:
        log.warning(
            "Assistant %s asks for tools missing on the MCP server: %s",
            assistant.assistant_id,
            missing,
        )
    return [available[name] for name in wanted if name in available]

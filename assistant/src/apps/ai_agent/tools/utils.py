from __future__ import annotations

import traceback
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Optional,
    Union,
)

from celery.schedules import crontab
from itstep_logger import get_logger
from langchain_core.utils.function_calling import convert_to_openai_function
from pydantic import BaseModel

from apps.ai_agent.tools.itstep_mcp_server import ItStepMCPServer
from apps.ai_agent.tools.local_db_search import VectorSearchTool
from apps.assistants.assistant_class import Assistant

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool

logger = get_logger()


def convert_to_neuro_tool(
        tool: Union[dict[str, Any], type[BaseModel], Callable, BaseTool],
        *,
        strict: Optional[bool] = None,
) -> dict[str, Any]:
    """Convert a tool-like object to an OpenAI tool schema.

    OpenAI tool schema reference:
    https://platform.openai.com/docs/api-reference/chat/create#chat-create-tools

    Args:
        tool:
            Either a dictionary, a pydantic.BaseModel class, Python function, or
            BaseTool. If a dictionary is passed in, it is
            assumed to already be a valid OpenAI function, a JSON schema with
            top-level 'title' key specified, an Anthropic format
            tool, or an Amazon Bedrock Converse format tool.
        strict:
            If True, model output is guaranteed to exactly match the JSON Schema
            provided in the function definition. If None, ``strict`` argument will not
            be included in tool definition.

    Returns:
        A dict version of the passed in tool which is compatible with the
        OpenAI tool-calling API.

    """
    # Import locally to prevent circular import
    from langchain_core.tools import Tool  # noqa: PLC0415

    if isinstance(tool, Tool) and (tool.metadata or {}).get("type") == "custom_tool":
        oai_tool = {
            "name": tool.name,
            "description": tool.description,
        }
        if tool.metadata is not None and "format" in tool.metadata:
            oai_tool["format"] = tool.metadata["format"]
        return oai_tool
    oai_function = convert_to_openai_function(tool, strict=strict)

    for property_data in oai_function.get("parameters", {}).get("properties", {}).values():
        if "type" in property_data and isinstance(property_data["type"], list):
            property_type = None
            for t in property_data["type"]:
                if t != "null":
                    property_type = t
                    break
            property_data["type"] = property_type
        # Gemini rejects array properties without an `items` schema
        if property_data.get("type") == "array" and "items" not in property_data:
            property_data["items"] = {"type": "string"}
    if oai_function.get("parameters", {}).get("properties") == {}:
        oai_function["parameters"]["properties"] = None
    return oai_function


def crontab_from_string(cron_string: str):
    # Splits "*/1 * * * *" into 5 pieces
    minute, hour, day_of_month, month_of_year, day_of_week = cron_string.split()

    return crontab(
        minute=minute,
        hour=hour,
        day_of_month=day_of_month,
        month_of_year=month_of_year,
        day_of_week=day_of_week
    )

# Maps assistant tool keys to their MCP server project identifiers
_MCP_SERVER_KEYS = {
    "itstep_mcp": None,
    "itstep_mcp_lbapi": "mcp_lbapi",
    "itstep_mcp_sintegrum": "mcp_sintegrum",
}


def get_tools_for_assistant(assistant: Assistant):
    tools = []
    specific_tool_names = []
    # LOG-6246 (ТИМЧАСОВО): збираємо факти для одного підсумкового логу — щоб
    # не сипати подіями на кожен запуск кожного асистента.
    _dbg_mcp_total: Optional[int] = None
    _dbg_looking_for: list[str] = []
    _dbg_matched: list[str] = []

    for tool_key in assistant.tools:
        if tool_key in _MCP_SERVER_KEYS:
            # Server key — fetch all tools from the corresponding MCP server
            tools += ItStepMCPServer(_MCP_SERVER_KEYS[tool_key]).get_tools()
        else:
            specific_tool_names.append(tool_key)

    if specific_tool_names:
        # Exclude tools already loaded via server keys to avoid duplicates
        existing_names = {t.name for t in tools}
        name_set = set(specific_tool_names) - existing_names
        if name_set:
            # LOG-6246 (ТИМЧАСОВО): досі цей мережевий виклик був нічим не
            # прикритий — якщо MCP відпадає або таймаутить, список лишається
            # порожнім, і модель, бачачи згадку тула лише в промпті, імітує
            # виклик текстом. Поведінку не міняємо, лише фіксуємо причину.
            try:
                all_mcp_tools = ItStepMCPServer().get_tools()
            except Exception as exc:  # noqa: BLE001
                logger.error(
                    f"[LOG-6246] MCP get_tools FAILED "
                    f"assistant={getattr(assistant, 'assistant_id', None)} "
                    f"looking_for={sorted(name_set)}: "
                    f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
                )
                raise

            matched = [t for t in all_mcp_tools if t.name in name_set]
            _dbg_mcp_total = len(all_mcp_tools)
            _dbg_looking_for = sorted(name_set)
            _dbg_matched = [t.name for t in matched]
            tools += matched

    if assistant.documents:
        tools.append(VectorSearchTool(assistant.vector_store_obj))

    _log_tools_diagnostics(
        assistant, tools, _dbg_mcp_total, _dbg_looking_for, _dbg_matched
    )

    return tools


# LOG-6246 (ТИМЧАСОВА ДІАГНОСТИКА, прибрати разом із викликом вище).
# Асистент logbook_loss_feedback_analyze отримував від моделі ТЕКСТ із виглядом
# виклику функції замість справжнього tool-call. Логуємо ВУЗЬКО, щоб не шуміти:
#   1) проблемний випадок у будь-кого — тули просили, а не дійшло жодного;
#   2) наш асистент — завжди, бо тут потрібна повна картина, а прогонів мало.
_DBG_TOOL = "record_loss_feedback_reason"


def _log_tools_diagnostics(
        assistant: Assistant,
        tools: list,
        mcp_total: Optional[int],
        looking_for: list[str],
        matched: list[str],
) -> None:
    requested = list(assistant.tools or [])
    is_broken = bool(requested) and not tools
    is_target = _DBG_TOOL in requested

    if not (is_broken or is_target):
        return

    logger.error(
        f"[LOG-6246] tools resolved "
        f"reason={'EMPTY_RESULT' if is_broken else 'target-assistant'} "
        f"assistant={getattr(assistant, 'assistant_id', None)} "
        f"requested={requested} "
        f"mcp_total={mcp_total} looking_for={looking_for} matched={matched} "
        f"result_count={len(tools)} "
        f"result_names={[getattr(t, 'name', '?') for t in tools]}"
    )

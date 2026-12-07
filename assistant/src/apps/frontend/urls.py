from flask import Blueprint
from itstep_flask_swagger import (
    arguments,
    response
)

from apps.frontend.docs import GetModelRequestSchema, ProvidersSchema, ToolsSchema

frontend_blueprint = Blueprint("Frontend", __name__)

# Провайдер -> его модели. ОДИН источник правды для /providers и /models: раньше это
# были два независимых списка, и они разъехались — deepSeek отсутствовал в /providers,
# поэтому его модели были недостижимы из админки, хотя neuro его маршрутизирует.
#
# Ключ провайдера уходит в neuro КАК ЕСТЬ: apps/ai_agent/neuro_chat_model/neuro_model.py
# кладёт его в "service". Поэтому имя обязано совпадать с neuro GET /api/v1/services
# (сейчас: claude, contentGenerator, deepSeek, gemini, grok, openAi) — иначе ассистент
# создаётся, а запуск падает на стороне neuro.
_PROVIDER_MODELS: dict[str, list[str]] = {
    "openAi": [
        "gpt-3.5-turbo",
        "gpt-4",
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-5",
        "gpt-5-mini",
        "gpt-5-mini-2025-08-07",
        "gpt-5.2",
    ],
    "gemini": [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.5-pro",
        "gemini-3.1-pro-preview",
        "gemini-3.1-pro-preview-customtools",
    ],
    "claude": [
        "claude-opus-4-7",
        "claude-opus-4-8",
        "claude-sonnet-4-6",
        "claude-sonnet-5",
        "claude-haiku-4-5-20251001",
    ],
    "deepSeek": [
        "deepseek-v4-flash-vision-exp",
    ],
    "LlamaAi": ["Llama4Scout", "Llama3-2-1B", "Llama3-2-3B"],
}


@frontend_blueprint.get("/providers")
@response(ProvidersSchema)
def get_providers():
    return {
        "services": list(_PROVIDER_MODELS.keys())
    }, 200


@frontend_blueprint.get("/tools")
@response(ToolsSchema)
def get_tools():
    from apps.ai_agent.tools.itstep_mcp_server import ItStepMCPServer  # noqa: PLC0415
    from apps.ai_agent.tools.utils import _MCP_SERVER_KEYS  # noqa: PLC0415

    try:
        tools = [
            {"name": tool.name, "description": tool.description or ""}
            for tool in ItStepMCPServer().get_tools()
        ]
    except Exception as e:
        return {"error": str(e)}, 500

    return {
        "servers": list(_MCP_SERVER_KEYS.keys()),
        "tools": tools,
    }, 200


@frontend_blueprint.get("/models")
@arguments(GetModelRequestSchema)
@response(ProvidersSchema)
def get_models(data):
    provider = data["provider"]

    return {
        "models": _PROVIDER_MODELS.get(provider, [])
    }, 200

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from apps.assistants.assistant_class import Assistant
from apps.assistants.docs import (
    AssistantsListRequest,
    AssistantsListSchema,
    AssistantStatsRequest,
    AssistantStatsResponse,
    CreateAssistantRequest,
    CreateAssistantResponse,
    ModifyAssistantRequest,
)
from apps.assistants.sql_service import (
    delete_assistant,
    get_assistants_from_filter,
    update_assistant,
)
from apps.general import auth
from apps.general.errors import error_response
from apps.general.general_docs import ObjectDeletedSchema
from apps.runs.sql_service import get_assistant_run_stats

assistant_router = APIRouter(
    tags=["Assistants"], dependencies=[Depends(auth.token_required)]
)


@assistant_router.post("/assistants", response_model=CreateAssistantResponse)
async def create_assistant(data: CreateAssistantRequest) -> JSONResponse:
    """Create a new assistant."""
    try:
        return JSONResponse(await Assistant.create_assistant(data.to_data()))
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@assistant_router.get("/assistants", response_model=AssistantsListSchema)
async def list_assistants(
    data: Annotated[AssistantsListRequest, Query()],
) -> JSONResponse:
    """Retrieve a list of all assistants with optional filtering."""
    try:
        return JSONResponse(await Assistant.list_assistants(data.to_data()))
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@assistant_router.get(
    "/assistants/{assistant_id}", response_model=CreateAssistantResponse
)
async def retrieve_assistant(assistant_id: str) -> JSONResponse:
    """Retrieve a specific assistant by ID (or alias)."""
    try:
        assistant = await Assistant.get_assistant_from_id(assistant_id)
        if assistant:
            return JSONResponse(assistant.to_dict())
        return error_response("Assistant not found.", 404)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@assistant_router.post(
    "/assistants/{assistant_id}", response_model=CreateAssistantResponse
)
async def modify_assistants(
    assistant_id: str, data: ModifyAssistantRequest
) -> JSONResponse:
    """Modify an existing assistant: only the fields the client sent are updated."""
    try:
        if not await get_assistants_from_filter(assistant_id=assistant_id):
            return error_response("Assistant not found.", 404)
        await update_assistant(assistant_id, data.to_data())
        assistant = await Assistant.get_assistant_from_id(assistant_id)
        return JSONResponse(assistant.to_dict())
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@assistant_router.delete(
    "/assistants/{assistant_id}", response_model=ObjectDeletedSchema
)
async def delete_assistants(assistant_id: str) -> JSONResponse:
    """Delete an assistant by ID."""
    try:
        if not await get_assistants_from_filter(assistant_id=assistant_id):
            return error_response("Assistant not found", 404)
        if await delete_assistant(assistant_id):
            return JSONResponse(
                {"id": assistant_id, "object": "assistant.deleted", "deleted": True}
            )
        return error_response("Assistant not found", 404)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@assistant_router.get(
    "/assistants/{assistant_id}/stats", response_model=AssistantStatsResponse
)
async def assistant_stats(
    assistant_id: str, data: Annotated[AssistantStatsRequest, Query()]
) -> JSONResponse:
    """Aggregated run statistics for an assistant."""
    if not await get_assistants_from_filter(assistant_id=assistant_id):
        return error_response("Assistant not found", 404)
    try:
        return JSONResponse(await get_assistant_run_stats(assistant_id, days=data.days))
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from apps.assistants.sql_service import get_assistants_from_filter
from apps.general import auth
from apps.general.errors import error_response
from apps.prompts.docs import (
    ListPromptsSchema,
    ModifyPromptRequest,
    PromptSchema,
    PromptSchemaListItem,
    PromptsListSchema,
    PromptVariableResponse,
    PromptVariableSchema,
    PromptVariablesListSchema,
)
from apps.prompts.prompt_class import Prompt
from apps.prompts.sql_service import (
    delete_prompt,
    delete_prompt_variable,
    get_prompt_by_id,
    get_prompts_from_filters,
    list_prompt_variables,
    update_prompt,
    upsert_prompt_variable,
)

prompts_router = APIRouter(
    tags=["Prompts"], dependencies=[Depends(auth.token_required)]
)


@prompts_router.post(
    "/assistants/{assistant_id}/prompts",
    response_model=PromptSchemaListItem,
    status_code=202,
)
async def create_prompt(assistant_id: str, data: PromptSchema) -> JSONResponse:
    """Create a new prompt for an assistant (404 unknown assistant, 422 duplicate language)."""
    assistant = await get_assistants_from_filter(assistant_id=assistant_id)
    if not assistant:
        return error_response("Assistant not found", 404)
    if await get_prompts_from_filters(assistant_id, data.language):
        return error_response(
            "Duplicate prompt error. Prompt with same language already exist.", 422
        )
    try:
        return JSONResponse(
            (await Prompt.create_prompt(data.to_data(), assistant)).to_dict(), 202
        )
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@prompts_router.get(
    "/assistants/{assistant_id}/prompts", response_model=PromptsListSchema
)
async def list_prompts(
    assistant_id: str, data: Annotated[ListPromptsSchema, Query()]
) -> JSONResponse:
    """Retrieve a list of prompts for an assistant with optional filtering."""
    if not await get_assistants_from_filter(assistant_id=assistant_id):
        return error_response("Assistant not found", 404)
    try:
        payload = data.to_data()
        payload["assistant_id"] = assistant_id
        return JSONResponse(await Prompt.prompt_list(payload))
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@prompts_router.post(
    "/assistants/{assistant_id}/prompts/{prompt_id}",
    response_model=PromptSchemaListItem,
)
async def modify_prompts(
    assistant_id: str, prompt_id: str, data: ModifyPromptRequest
) -> JSONResponse:
    """Modify an existing prompt for an assistant."""
    try:
        if not await get_prompt_by_id(prompt_id=prompt_id):
            return error_response("Prompt not found.", 404)
        await update_prompt(assistant_id, prompt_id, data.to_data())
        return JSONResponse((await get_prompt_by_id(prompt_id=prompt_id)).to_dict())
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@prompts_router.delete("/assistants/{assistant_id}/prompts/{prompt_id}")
async def delete_prompts(assistant_id: str, prompt_id: str) -> JSONResponse:
    """Delete a prompt for an assistant (404 unknown, 422 when it is the last prompt)."""
    try:
        if not await get_assistants_from_filter(assistant_id=assistant_id):
            return error_response("Assistant not found", 404)
        prompts = await Prompt.prompt_list({"assistant_id": assistant_id})
        if len(prompts["data"]) == 1:
            return error_response("Cant delete last prompt", 422)
        if not await get_prompt_by_id(prompt_id):
            return error_response("Prompt not found", 404)
        if await delete_prompt(assistant_id, prompt_id):
            return JSONResponse(
                {"id": prompt_id, "object": "assistant.prompt.deleted", "deleted": True}
            )
        return error_response("Prompt not found", 404)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@prompts_router.get("/prompt-variables", response_model=PromptVariablesListSchema)
async def list_prompt_variables_view() -> JSONResponse:
    """List global prompt formatting variables."""
    return JSONResponse({"object": "list", "data": await list_prompt_variables()})


@prompts_router.post("/prompt-variables", response_model=PromptVariableResponse)
async def upsert_prompt_variable_view(data: PromptVariableSchema) -> JSONResponse:
    """Create or update a global prompt variable; thread metadata `prompt_data` still overrides it per thread."""
    try:
        return JSONResponse(await upsert_prompt_variable(data.name, data.value))
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@prompts_router.delete("/prompt-variables/{name}")
async def delete_prompt_variable_view(name: str) -> JSONResponse:
    """Delete a global prompt formatting variable."""
    try:
        if not await delete_prompt_variable(name):
            return error_response("Variable not found", 404)
        return JSONResponse(
            {"name": name, "object": "prompt.variable.deleted", "deleted": True}
        )
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)

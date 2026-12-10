from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from apps.assistants.sql_service import get_assistants_from_filter
from apps.general import auth
from apps.general.errors import error_response
from apps.general.general_docs import ListModelRequest, ObjectDeletedSchema
from apps.threads.docs import (
    CreateTreadSchema,
    ModifyThreadRequest,
    ThreadResponse,
    ThreadsListSchema,
)
from apps.threads.sql_service import (
    delete_thread,
    get_thread_obj_from_id,
    update_thread,
)
from apps.threads.thread_class import Thread

threads_router = APIRouter(
    tags=["Threads"], dependencies=[Depends(auth.token_required)]
)


@threads_router.post("/threads", response_model=ThreadResponse)
async def create_threads(data: CreateTreadSchema) -> JSONResponse:
    try:
        return JSONResponse((await Thread.create_thread(data.to_data())).__dict__())
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@threads_router.get("/threads/{thread_id}", response_model=ThreadResponse)
async def retrieve_threads(thread_id: str) -> JSONResponse:
    if not await get_thread_obj_from_id(thread_id):
        return error_response("Thread not found", 404)
    return JSONResponse((await Thread.get_thread_from_id(thread_id)).__dict__())


@threads_router.post("/threads/{thread_id}", response_model=ThreadResponse)
async def modify_threads(thread_id: str, data: ModifyThreadRequest) -> JSONResponse:
    try:
        if not await get_thread_obj_from_id(thread_id):
            return error_response("Thread not found.", 404)
        await update_thread(thread_id, data.to_data())
        return JSONResponse((await Thread.get_thread_from_id(thread_id)).__dict__())
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@threads_router.delete("/threads/{thread_id}", response_model=ObjectDeletedSchema)
async def delete_threads(thread_id: str) -> JSONResponse:
    if not await get_thread_obj_from_id(thread_id):
        return error_response("Thread not found", 404)
    try:
        await delete_thread(thread_id)
        return JSONResponse(
            {"id": thread_id, "object": "thread.deleted", "deleted": True}
        )
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@threads_router.get(
    "/assistants/{assistant_id}/threads", response_model=ThreadsListSchema
)
async def list_threads_by_assistant(
    assistant_id: str, data: Annotated[ListModelRequest, Query()]
) -> JSONResponse:
    """Retrieve a list of threads for a specific assistant with optional filtering."""
    if not await get_assistants_from_filter(assistant_id=assistant_id):
        return error_response("Assistant not found", 404)
    try:
        threads, total_count = await Thread.get_threads_from_assistant(
            assistant_id=assistant_id,
            after=data.after,
            before=data.before,
            limit=data.limit,
            offset=data.offset,
            order=data.order,
        )
        return JSONResponse(
            {
                "object": "list",
                "data": [thread.__dict__() for thread in threads],
                "limit": data.limit,
                "offset": data.offset,
                "total": total_count,
            }
        )
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)

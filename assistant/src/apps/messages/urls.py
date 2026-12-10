from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from apps.general import auth
from apps.general.errors import error_response
from apps.general.general_docs import ObjectDeletedSchema
from apps.messages.docs import (
    FeedbackSchema,
    ListMessagesSchema,
    MessageSchema,
    MessagesListSchema,
    ModifyMessageRequest,
    ThreadMessageSchema,
)
from apps.messages.message_class import Message
from apps.messages.sql_service import (
    delete_message,
    get_messages_from_filters,
    update_message,
)
from apps.threads.sql_service import get_thread_obj_from_id

messages_router = APIRouter(
    tags=["Messages"], dependencies=[Depends(auth.token_required)]
)


@messages_router.post(
    "/threads/{thread_id}/messages", response_model=ThreadMessageSchema
)
async def create_message(thread_id: str, data: MessageSchema) -> JSONResponse:
    """Create a new message in a thread."""
    if not await get_thread_obj_from_id(thread_id):
        return error_response("Thread not found", 404)
    try:
        payload = data.to_data()
        payload["thread_id"] = thread_id
        return JSONResponse((await Message.create_message(payload)).__dict__())
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@messages_router.get("/threads/{thread_id}/messages", response_model=MessagesListSchema)
async def list_messages(
    thread_id: str, data: Annotated[ListMessagesSchema, Query()]
) -> JSONResponse:
    """Retrieve a list of messages in a thread with optional filtering."""
    if not await get_thread_obj_from_id(thread_id):
        return error_response("Thread not found", 404)
    try:
        payload = data.to_data()
        payload["thread_id"] = thread_id
        return JSONResponse(await Message.messages_list(payload))
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@messages_router.get(
    "/threads/{thread_id}/messages/{message_id}", response_model=ThreadMessageSchema
)
async def retrieve_messages(thread_id: str, message_id: str) -> JSONResponse:
    """Retrieve a specific message from a thread."""
    if not await get_thread_obj_from_id(thread_id):
        return error_response("Thread not found", 404)
    try:
        message = await Message.get_message_from_id(thread_id, message_id)
        if message:
            return JSONResponse(message.__dict__())
        return error_response("Message not found.", 404)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@messages_router.post(
    "/threads/{thread_id}/messages/{message_id}", response_model=ThreadMessageSchema
)
async def modify_messages(
    thread_id: str, message_id: str, data: ModifyMessageRequest
) -> JSONResponse:
    """Modify an existing message in a thread."""
    try:
        if not await get_messages_from_filters(
            thread_id=thread_id, message_id=message_id
        ):
            return error_response("Message not found.", 404)
        await update_message(thread_id, message_id, data.to_data())
        message = await Message.get_message_from_id(thread_id, message_id)
        return JSONResponse(message.__dict__())
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@messages_router.delete(
    "/threads/{thread_id}/messages/{message_id}", response_model=ObjectDeletedSchema
)
async def delete_messages(thread_id: str, message_id: str) -> JSONResponse:
    """Delete a specific message from a thread."""
    try:
        if not await get_messages_from_filters(
            thread_id=thread_id, message_id=message_id
        ):
            return error_response("Message not found.", 404)
        if await delete_message(thread_id, message_id):
            return JSONResponse(
                {"id": message_id, "object": "thread.message.deleted", "deleted": True}
            )
        return error_response("Message not found", 404)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)


@messages_router.post("/messages/{message_id}/feedback")
async def message_feedback(message_id: str, data: FeedbackSchema) -> JSONResponse:
    """Rate an assistant message. rating=bad with a correction is remembered as a fact of the thread's user."""
    try:
        result = await Message.add_feedback(message_id, data.rating, data.correction)
        if result is None:
            return error_response("Message not found.", 404)
        return JSONResponse(result)
    except Exception as e:  # noqa: BLE001
        return error_response(str(e), 500)

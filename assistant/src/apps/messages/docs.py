from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue, StringConstraints

from apps.general.general_docs import (
    ApiModel,
    ListModelRequest,
    ListResponseSchema,
    MetadataKey,
)

MetadataValue = Annotated[str, StringConstraints(max_length=512)]


class MessageSchema(ApiModel):
    role: Literal["user", "assistant", "system"] = Field(
        description="The role of the message sender (e.g., 'user', 'assistant')."
    )
    content: str = Field(description="The content of the message.")
    metadata: dict[MetadataKey, MetadataValue] = Field(
        default_factory=dict, description="Set of up to 16 key-value metadata pairs."
    )


class ListMessagesSchema(ListModelRequest):
    run_id: str | None = Field(
        default=None, description="Filter messages by the run ID that generated them."
    )
    # When 0 (default), tool-call and tool-result messages are hidden from the response
    technical_messages: int = Field(
        default=0,
        description="Include tool call and tool result messages. Pass 1 to include them.",
    )


class ModifyMessageRequest(ApiModel):
    metadata: dict[str, JsonValue] | None = Field(
        default=None,
        description="Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars).",
    )


class ThreadMessageSchema(BaseModel):
    id: str
    object: str
    created_at: int
    assistant_id: str | None = None
    thread_id: str
    run_id: str | None = None
    role: str
    content: list[MessageSchema]
    metadata: dict[str, JsonValue]


class MessagesListSchema(ListResponseSchema):
    """List of messages with pagination."""

    data: list[ThreadMessageSchema]  # type: ignore[assignment]


class FeedbackSchema(ApiModel):
    rating: Literal["good", "bad"] = Field(description="good or bad.")
    correction: str | None = Field(
        default=None,
        min_length=1,
        max_length=2000,
        description="What the answer should have said; with rating=bad it is remembered for this user.",
    )

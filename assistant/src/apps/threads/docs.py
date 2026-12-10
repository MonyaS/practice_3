from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, JsonValue

from apps.general.general_docs import (
    ApiModel,
    ListResponseSchema,
    MetadataKey,
    ToolResourcesSchema,
)
from apps.messages.docs import MessageSchema

MAX_USER_ID_CHARS = 100  # user_facts.user_id is VARCHAR(100)


def validate_thread_metadata(
    metadata: dict[str, JsonValue],
) -> dict[str, JsonValue]:
    """user_id keys long-term memory: when present it must be a string that fits the column."""
    user_id = (metadata or {}).get("user_id")
    if user_id in (None, ""):
        return metadata
    if not isinstance(user_id, str) or len(user_id) > MAX_USER_ID_CHARS:
        raise ValueError(
            f"user_id must be a string of at most {MAX_USER_ID_CHARS} characters."
        )
    return metadata


ThreadMetadata = Annotated[
    dict[MetadataKey, JsonValue], AfterValidator(validate_thread_metadata)
]


class CreateTreadSchema(ApiModel):
    messages: list[MessageSchema] | None = Field(
        default=None, description="A list of messages to start the thread with."
    )
    metadata: ThreadMetadata = Field(
        default_factory=dict,
        description="Set of 16 key-value pairs for structured metadata.",
    )
    tool_resources: ToolResourcesSchema | None = Field(
        default=None,
        description="Resources available to the assistant's tools in this thread.",
    )


class ModifyThreadRequest(ApiModel):
    metadata: ThreadMetadata | None = Field(
        default=None,
        description="Set of 16 key-value pairs that can be attached to an object. Keys are strings with a maximum length of 64 characters. Values are strings with a maximum length of 512 characters.",
    )
    tool_resources: ToolResourcesSchema | None = Field(
        default=None,
        description="A set of resources that are made available to the assistant's tools in this thread. The resources are specific to the type of tool.",
    )


class ThreadResponse(BaseModel):
    """Single thread response schema."""

    id: str = Field(description="The identifier of the thread")
    object: str = Field(description="The object type, which is always 'thread'")
    created_at: int = Field(
        description="The Unix timestamp when the thread was created"
    )
    metadata: dict[str, JsonValue] | None = Field(
        default=None, description="Set of key-value pairs attached to this object"
    )
    messages: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="The list of messages in the thread"
    )
    tool_resources: dict[str, JsonValue] | None = Field(
        default=None, description="Resources available to the thread's tools"
    )


class ThreadsListSchema(ListResponseSchema):
    """List of threads with pagination."""

    data: list[ThreadResponse]  # type: ignore[assignment]

from __future__ import annotations

from marshmallow import EXCLUDE, Schema, ValidationError, fields, validate

from apps.general.general_docs import ListResponseSchema, ToolResourcesSchema
from apps.messages.docs import MessageSchema

MAX_USER_ID_CHARS = 100  # user_facts.user_id is VARCHAR(100)


def validate_thread_metadata(metadata: dict) -> None:
    """user_id keys long-term memory: when present it must be a string that fits the column."""
    user_id = metadata.get("user_id")
    if user_id in (None, ""):
        return
    if not isinstance(user_id, str) or len(user_id) > MAX_USER_ID_CHARS:
        raise ValidationError(
            f"user_id must be a string of at most {MAX_USER_ID_CHARS} characters."
        )


class CreateTreadSchema(Schema):
    messages = fields.List(
        fields.Nested(MessageSchema),
        required=False,
        metadata={"description": "A list of messages to start the thread with."},
    )

    metadata = fields.Dict(
        keys=fields.Str(validate=validate.Length(max=64)),
        values=fields.Raw(),
        validate=validate_thread_metadata,
        load_default={},
        required=False,
        metadata={"description": "Set of 16 key-value pairs for structured metadata."},
    )

    tool_resources = fields.Nested(
        ToolResourcesSchema,
        allow_none=True,
        required=False,
        metadata={
            "description": "Resources available to the assistant's tools in this thread."
        },
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ModifyThreadRequest(Schema):
    metadata = fields.Dict(
        keys=fields.Str(validate=validate.Length(max=64)),
        values=fields.Raw(),
        validate=validate_thread_metadata,
        required=False,
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings with a maximum length of 64 characters. Values are strings with a maximum length of 512 characters."
        },
    )

    tool_resources = fields.Nested(
        ToolResourcesSchema,
        allow_none=True,
        required=False,
        metadata={
            "description": "A set of resources that are made available to the assistant's tools in this thread. The resources are specific to the type of tool."
        },
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ThreadResponse(Schema):
    """Single thread response schema."""

    id = fields.Str(metadata={"description": "The identifier of the thread"})
    object = fields.Str(
        metadata={"description": "The object type, which is always 'thread'"}
    )
    created_at = fields.Int(
        metadata={"description": "The Unix timestamp when the thread was created"}
    )
    metadata = fields.Dict(
        allow_none=True,
        metadata={"description": "Set of key-value pairs attached to this object"},
    )
    messages = fields.List(
        fields.Dict(), metadata={"description": "The list of messages in the thread"}
    )
    tool_resources = fields.Dict(
        allow_none=True,
        metadata={"description": "Resources available to the thread's tools"},
    )


class ThreadsListSchema(ListResponseSchema):
    """List of threads with pagination."""

    data = fields.List(fields.Nested(ThreadResponse), required=True)

from __future__ import annotations

from marshmallow import EXCLUDE, Schema, fields, validate

from apps.general.general_docs import ListModelRequest, ListResponseSchema


class MessageSchema(Schema):
    role = fields.Str(
        required=True,
        validate=validate.OneOf(["user", "assistant", "system"]),
        metadata={
            "description": "The role of the message sender (e.g., 'user', 'assistant')."
        },
    )
    content = fields.Str(
        required=True, metadata={"description": "The content of the message."}
    )

    metadata = fields.Dict(
        keys=fields.Str(validate=validate.Length(max=64)),
        values=fields.Str(validate=validate.Length(max=512)),
        load_default={},
        required=False,
        metadata={"description": "Set of up to 16 key-value metadata pairs."},
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ListMessagesSchema(ListModelRequest):
    run_id = fields.Str(
        required=False,
        allow_none=True,
        metadata={"description": "Filter messages by the run ID that generated them."},
    )
    # When 0 (default), tool-call and tool-result messages are hidden from the response
    technical_messages = fields.Int(
        required=False,
        load_default=0,
        metadata={
            "description": "Include tool call and tool result messages. Pass 1 to include them."
        },
    )

    class Meta:
        unknown = EXCLUDE


class ModifyMessageRequest(Schema):
    metadata = fields.Dict(
        required=False,
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars)."
        },
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ThreadMessageSchema(Schema):
    id = fields.Str(required=True)
    object = fields.Str(required=True)
    created_at = fields.Int(required=True)
    assistant_id = fields.Str(allow_none=True)
    thread_id = fields.Str(required=True)
    run_id = fields.Str(allow_none=True)
    role = fields.Str(required=True)
    content = fields.List(fields.Nested(MessageSchema), required=True)
    metadata = fields.Dict(required=True)


class MessagesListSchema(ListResponseSchema):
    """List of messages with pagination."""

    data = fields.List(fields.Nested(ThreadMessageSchema), required=True)


class FeedbackSchema(Schema):
    rating = fields.Str(
        required=True,
        validate=validate.OneOf(["good", "bad"]),
        metadata={"description": "good or bad."},
    )
    correction = fields.Str(
        required=False,
        load_default=None,
        validate=validate.Length(min=1, max=2000),
        metadata={
            "description": "What the answer should have said; with rating=bad it is remembered for this user."
        },
    )

    class Meta:
        unknown = EXCLUDE

from marshmallow import Schema, fields, validate, EXCLUDE

from apps.general.general_docs import ToolResourcesSchema, ListResponseSchema
from apps.messages.docs import MessageSchema


class CreateTreadSchema(Schema):
    messages = fields.List(
        fields.Nested(MessageSchema),
        required=False,
        metadata={"description": "A list of messages to start the thread with."}
    )

    metadata = fields.Dict(
        keys=fields.Str(validate=validate.Length(max=64)),
        values=fields.Raw(),
        load_default={},
        required=False,
        metadata={
            "description": "Set of 16 key-value pairs for structured metadata."
        }
    )

    tool_resources = fields.Nested(
        ToolResourcesSchema,
        allow_none=True,
        required=False,
        metadata={
            "description": "Resources available to the assistant's tools in this thread."
        }
    )
    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE

class ModifyThreadRequest(Schema):
    metadata = fields.Dict(
        keys=fields.Str(validate=validate.Length(max=64)),
        values=fields.Raw(),
        required=False,
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings with a maximum length of 64 characters. Values are strings with a maximum length of 512 characters."
        }
    )

    tool_resources = fields.Nested(
        ToolResourcesSchema,
        allow_none=True,
        required=False,
        metadata={
            "description": "A set of resources that are made available to the assistant's tools in this thread. The resources are specific to the type of tool."
        }
    )
    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ThreadResponse(Schema):
    """Single thread response schema."""
    id = fields.Str(metadata={"description": "The identifier of the thread"})
    object = fields.Str(metadata={"description": "The object type, which is always 'thread'"})
    created_at = fields.Int(metadata={"description": "The Unix timestamp when the thread was created"})
    metadata = fields.Dict(allow_none=True, metadata={"description": "Set of key-value pairs attached to this object"})
    messages = fields.List(fields.Dict(), metadata={"description": "The list of messages in the thread"})
    tool_resources = fields.Dict(allow_none=True, metadata={"description": "Resources available to the thread's tools"})


class ThreadsListSchema(ListResponseSchema):
    """List of threads with pagination."""
    data = fields.List(fields.Nested(ThreadResponse), required=True)


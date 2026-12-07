from __future__ import annotations

from marshmallow import EXCLUDE, Schema, fields, validate

from apps.general.general_docs import (
    ListResponseSchema,
    ResponseFormatSchema,
    ToolChoiceSchema,
    TruncationStrategySchema,
)
from apps.messages.docs import MessageSchema
from apps.threads.docs import CreateTreadSchema


class ConfirmRunSchema(Schema):
    approve = fields.Bool(
        required=True,
        metadata={
            "description": "true: execute the pending side-effect action; false: decline it."
        },
    )

    class Meta:
        unknown = EXCLUDE


class CreateRunSchema(Schema):
    assistant_id = fields.Str(
        required=True,
        metadata={"description": "The ID of the assistant to use to execute this run."},
    )
    additional_instructions = fields.Str(
        allow_none=True,
        metadata={
            "description": "Appends additional instructions at the end of the run."
        },
    )
    additional_messages = fields.List(
        fields.Nested(MessageSchema),
        allow_none=True,
        metadata={"description": "Additional messages to prepend to the thread."},
    )
    instructions = fields.Str(
        allow_none=True,
        metadata={"description": "Overrides the instructions of the assistant."},
    )
    max_completion_tokens = fields.Int(
        allow_none=True,
        metadata={
            "description": "Max number of completion tokens allowed across the run."
        },
    )
    max_prompt_tokens = fields.Int(
        allow_none=True,
        metadata={"description": "Max number of prompt tokens allowed across the run."},
    )
    metadata = fields.Dict(
        load_default={},
        metadata={"description": "Used to format prompt before invoke."},
    )
    language = fields.Str(
        allow_none=True, metadata={"description": "Specify some language for thread."}
    )
    model = fields.Str(
        allow_none=True, metadata={"description": "Optional override of the model ID."}
    )
    parallel_tool_calls = fields.Bool(
        load_default=True,
        metadata={"description": "Enable parallel function calling (default: true)."},
    )
    reasoning_effort = fields.Str(
        allow_none=True,
        validate=validate.OneOf(["minimal", "low", "medium", "high"]),
        metadata={"description": "Constrains reasoning effort for reasoning models."},
    )
    response_format = fields.Nested(
        ResponseFormatSchema,
        allow_none=True,
        metadata={
            "description": "Specifies structured output format (auto, json_schema, json_object)."
        },
    )
    stream = fields.Bool(
        allow_none=True,
        metadata={"description": "Whether to return SSE stream of run events."},
    )
    temperature = fields.Float(
        allow_none=True,
        validate=validate.Range(min=0, max=2),
        metadata={"description": "Sampling temperature (0–2, default 1)."},
    )
    tool_choice = fields.Nested(
        ToolChoiceSchema,
        allow_none=True,
        metadata={"description": "Controls which tool(s) are called by the model."},
    )
    tools = fields.List(
        fields.Dict(),
        allow_none=True,
        metadata={
            "description": "Optional override of the assistant’s tools for this run."
        },
    )
    top_p = fields.Float(
        allow_none=True,
        validate=validate.Range(min=0, max=1),
        metadata={"description": "Nucleus sampling parameter (0–1, default 1)."},
    )
    truncation_strategy = fields.Nested(
        TruncationStrategySchema,
        allow_none=True,
        metadata={
            "description": "Thread truncation strategy for controlling context window."
        },
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class CreateAndRunSchema(Schema):
    assistant_id = fields.Str(
        required=True,
        metadata={"description": "The ID of the assistant to use to execute this run."},
    )
    thread = fields.Nested(
        CreateTreadSchema,
        required=False,
        metadata={"description": "Thread configuration for the new thread."},
    )
    model = fields.Str(
        allow_none=True, metadata={"description": "Optional override of the model ID."}
    )
    instructions = fields.Str(
        allow_none=True,
        metadata={"description": "Overrides the instructions of the assistant."},
    )
    language = fields.Str(
        allow_none=True, metadata={"description": "Specify some language for thread."}
    )
    tools = fields.List(
        fields.Dict(),
        allow_none=True,
        metadata={
            "description": "Optional override of the assistant's tools for this run."
        },
    )
    metadata = fields.Dict(
        load_default={},
        metadata={"description": "Used to format prompt before invoke."},
    )
    temperature = fields.Float(
        allow_none=True,
        validate=validate.Range(min=0, max=2),
        metadata={"description": "Sampling temperature (0–2, default 1)."},
    )
    top_p = fields.Float(
        allow_none=True,
        validate=validate.Range(min=0, max=1),
        metadata={"description": "Nucleus sampling parameter (0–1, default 1)."},
    )
    response_format = fields.Nested(
        ResponseFormatSchema,
        allow_none=True,
        metadata={
            "description": "Specifies structured output format (auto, json_schema, json_object)."
        },
    )
    tool_choice = fields.Nested(
        ToolChoiceSchema,
        allow_none=True,
        metadata={"description": "Controls which tool(s) are called by the model."},
    )
    parallel_tool_calls = fields.Bool(
        load_default=True,
        metadata={"description": "Enable parallel function calling (default: true)."},
    )
    truncation_strategy = fields.Nested(
        TruncationStrategySchema,
        allow_none=True,
        metadata={
            "description": "Thread truncation strategy for controlling context window."
        },
    )
    max_prompt_tokens = fields.Int(
        allow_none=True,
        metadata={"description": "Max number of prompt tokens allowed across the run."},
    )
    max_completion_tokens = fields.Int(
        allow_none=True,
        metadata={
            "description": "Max number of completion tokens allowed across the run."
        },
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ModifyRunRequest(Schema):
    metadata = fields.Dict(
        keys=fields.Str(validate=validate.Length(max=64)),
        values=fields.Str(validate=validate.Length(max=512)),
        required=False,
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings with a maximum length of 64 characters. Values are strings with a maximum length of 512 characters."
        },
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class RunResponse(Schema):
    id = fields.Str(metadata={"description": "The identifier of the run"})
    object = fields.Str(
        metadata={"description": "The object type, which is always 'thread.run'"}
    )
    created_at = fields.Int(
        metadata={"description": "The Unix timestamp when the run was created"}
    )
    assistant_id = fields.Str(
        metadata={"description": "The ID of the assistant used for this run"}
    )
    thread_id = fields.Str(
        metadata={"description": "The ID of the thread that was executed on"}
    )
    status = fields.Str(
        validate=validate.OneOf(
            [
                "queued",
                "in_progress",
                "requires_action",
                "cancelling",
                "cancelled",
                "failed",
                "completed",
                "expired",
            ]
        ),
        metadata={"description": "The status of the run"},
    )
    started_at = fields.Int(
        allow_none=True,
        metadata={"description": "The Unix timestamp when the run was started"},
    )
    expires_at = fields.Int(
        allow_none=True,
        metadata={"description": "The Unix timestamp when the run expires"},
    )
    cancelled_at = fields.Int(
        allow_none=True,
        metadata={"description": "The Unix timestamp when the run was cancelled"},
    )
    failed_at = fields.Int(
        allow_none=True,
        metadata={"description": "The Unix timestamp when the run failed"},
    )
    completed_at = fields.Int(
        allow_none=True,
        metadata={"description": "The Unix timestamp when the run completed"},
    )
    last_error = fields.Dict(
        allow_none=True,
        metadata={"description": "The last error associated with this run"},
    )
    model = fields.Str(
        metadata={"description": "The model that the assistant used for this run"}
    )
    instructions = fields.Str(
        allow_none=True,
        metadata={
            "description": "The instructions that the assistant used for this run"
        },
    )
    incomplete_details = fields.Dict(
        allow_none=True,
        metadata={"description": "Details on why the run is incomplete"},
    )
    tools = fields.List(
        fields.Dict(),
        metadata={
            "description": "The list of tools that the assistant used for this run"
        },
    )
    metadata = fields.Dict(
        metadata={"description": "Set of key-value pairs attached to this object"}
    )
    usage = fields.Dict(
        allow_none=True,
        metadata={"description": "Usage statistics for the completion request"},
    )
    temperature = fields.Float(
        allow_none=True,
        metadata={"description": "The sampling temperature used for this run"},
    )
    top_p = fields.Float(
        allow_none=True,
        metadata={"description": "The nucleus sampling value used for this run"},
    )
    max_prompt_tokens = fields.Int(
        allow_none=True,
        metadata={
            "description": "The maximum number of prompt tokens specified for this run"
        },
    )
    max_completion_tokens = fields.Int(
        allow_none=True,
        metadata={
            "description": "The maximum number of completion tokens specified for this run"
        },
    )
    truncation_strategy = fields.Nested(
        TruncationStrategySchema,
        allow_none=True,
        metadata={"description": "The truncation strategy to use for the thread"},
    )
    response_format = fields.Str(
        allow_none=True, metadata={"description": "The response format of the tool"}
    )
    tool_choice = fields.Str(
        allow_none=True, metadata={"description": "The tool choice for this run"}
    )
    parallel_tool_calls = fields.Bool(
        metadata={
            "description": "Whether to enable parallel function calling during tool use"
        }
    )


class RunsListSchema(ListResponseSchema):
    """List of runs with pagination."""

    data = fields.List(fields.Nested(RunResponse), required=True)

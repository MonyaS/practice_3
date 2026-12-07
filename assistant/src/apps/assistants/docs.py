from __future__ import annotations

from marshmallow import EXCLUDE, Schema, ValidationError, fields, validate

from apps.general.general_docs import ListModelRequest, ListResponseSchema

ALLOWED_PROVIDERS = ("openai", "gemini", "anthropic")


def provider_validator(value: str) -> None:
    if value.lower() not in ALLOWED_PROVIDERS:
        raise ValidationError(
            f"provider must be one of {list(ALLOWED_PROVIDERS)} (case-insensitive)"
        )


def tool_item_validator(value):
    if isinstance(value, str):
        return
    if isinstance(value, dict):
        return
    raise ValidationError("Tool must be a string or a dictionary")


class ThreadMessageSchema(Schema):
    language = fields.Str(required=True)
    text = fields.Str(required=True)


class CreateAssistantRequest(Schema):
    alias = fields.Str(
        required=False,
        allow_none=True,
        load_default=None,
        metadata={
            "description": "Human-readable alias for the assistant. Can be used instead of assistant_id in API requests."
        },
    )
    provider = fields.Str(
        required=True,
        validate=provider_validator,
        metadata={
            "description": "LLM provider: openai, gemini or anthropic (case-insensitive)."
        },
    )
    model = fields.Str(
        required=True,
        metadata={
            "description": "ID of the model to use. You can use the List models API to see all of your available models, or see our Model overview for descriptions of them."
        },
    )

    description = fields.Str(
        required=False,
        allow_none=True,
        metadata={
            "description": "The description of the assistant. The maximum length is 512 characters."
        },
    )

    prompts = fields.List(
        fields.Nested(ThreadMessageSchema),
        required=True,
        metadata={
            "description": "The system instructions that the assistant uses. The maximum length is 256,000 characters."
        },
    )

    metadata = fields.Dict(
        required=False,
        load_default={},
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars)."
        },
    )

    name = fields.Str(
        required=False,
        allow_none=True,
        metadata={
            "description": "The name of the assistant. The maximum length is 256 characters."
        },
    )

    response_format = fields.Raw(
        required=False,
        allow_none=True,
        metadata={
            "description": "Specifies the format that the model must output. Can be 'auto', { 'type': 'json_object' }, or { 'type': 'json_schema', 'json_schema': {...} }."
        },
    )

    temperature = fields.Float(
        required=False,
        allow_none=True,
        metadata={
            "description": "What sampling temperature to use (0–2). Defaults to 1. Higher = more random, lower = more focused."
        },
    )

    tool_resources = fields.Dict(
        required=False,
        load_default={},
        metadata={
            "description": "A set of resources used by the assistant's tools. E.g., file IDs for code_interpreter or vector store IDs for file_search."
        },
    )

    tools = fields.List(
        fields.Raw(validate=tool_item_validator),
        required=False,
        metadata={
            "description": "A list of tools enabled on the assistant (max 128). Supported types: code_interpreter, file_search, function."
        },
    )

    top_p = fields.Float(
        required=False,
        metadata={
            "description": "Nucleus sampling. The model considers tokens within the top_p probability mass. Defaults to 1."
        },
    )
    max_completion_tokens = fields.Int(
        required=False,
        allow_none=True,
        validate=validate.Range(min=256, max=200000),
        metadata={
            "description": "Ceiling on the model's output tokens for this assistant. "
            "Leave empty to use the service default (8192). Raise it for "
            "reasoning models: they spend output tokens on thinking, and "
            "with the default ceiling they run out before writing the answer."
        },
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ModifyAssistantRequest(CreateAssistantRequest):
    provider = fields.Str(
        required=False,
        validate=provider_validator,
        metadata={
            "description": "LLM provider: openai, gemini or anthropic (case-insensitive)."
        },
    )
    model = fields.Str(
        required=False,
        metadata={
            "description": "ID of the model to use. You can use the List models API to see all of your available models, or see our Model overview for descriptions of them."
        },
    )
    alias = fields.Str(
        required=False,
        allow_none=True,
        metadata={
            "description": "Human-readable alias for the assistant. Can be used instead of assistant_id in API requests."
        },
    )
    metadata = fields.Dict(
        required=False,
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars)."
        },
    )
    tool_resources = fields.Dict(
        required=False,
        metadata={
            "description": "A set of resources used by the assistant's tools. E.g., file IDs for code_interpreter or vector store IDs for file_search."
        },
    )
    prompts = fields.Raw(load_only=True, dump_only=True)  # type: ignore[assignment]  # intentionally overrides the parent List field

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class CreateAssistantResponse(Schema):
    id = fields.Str(
        required=True, metadata={"description": "The identifier of the assistant."}
    )
    alias = fields.Str(
        allow_none=True,
        metadata={"description": "Human-readable alias for the assistant."},
    )
    object = fields.Str(
        required=True,
        metadata={"description": "The object type, which is always 'assistant'."},
    )
    created_at = fields.Float(
        required=True,
        metadata={"description": "The Unix timestamp when the assistant was created."},
    )
    name = fields.Str(
        allow_none=True, metadata={"description": "The name of the assistant."}
    )
    description = fields.Str(
        allow_none=True, metadata={"description": "The description of the assistant."}
    )
    provider = fields.Str(
        required=True,
        metadata={
            "description": "LLM provider: openai, gemini or anthropic (case-insensitive)."
        },
    )
    model = fields.Str(
        required=True, metadata={"description": "ID of the model to use."}
    )
    instructions = fields.Str(
        allow_none=True,
        metadata={"description": "The system instructions that the assistant uses."},
    )
    tools = fields.List(
        fields.Dict(),
        metadata={"description": "A list of tools enabled on the assistant."},
    )
    metadata = fields.Dict(
        metadata={"description": "Set of key-value pairs attached to the assistant."}
    )
    max_completion_tokens = fields.Int(
        required=False,
        allow_none=True,
        validate=validate.Range(min=256, max=200000),
        metadata={
            "description": "Ceiling on the model's output tokens for this assistant. "
            "Leave empty to use the service default (8192). Raise it for "
            "reasoning models: they spend output tokens on thinking, and "
            "with the default ceiling they run out before writing the answer."
        },
    )
    top_p = fields.Float(metadata={"description": "Nucleus sampling parameter."})
    temperature = fields.Float(metadata={"description": "Sampling temperature."})
    response_format = fields.Str(
        metadata={"description": "Response format specification."}
    )


class AssistantsListRequest(ListModelRequest):
    search = fields.Str(
        required=False,
        allow_none=True,
        load_default=None,
        metadata={
            "description": "Search assistants by name, alias or id (substring match)."
        },
    )


class AssistantsListSchema(ListResponseSchema):
    """List of assistants with pagination."""

    data = fields.List(fields.Nested(CreateAssistantResponse), required=True)


class AssistantStatsRequest(Schema):
    days = fields.Int(
        required=False,
        load_default=7,
        metadata={"description": "Aggregation window in days (default 7)."},
    )

    class Meta:
        unknown = EXCLUDE


class AssistantStatsResponse(Schema):
    object = fields.Str(metadata={"description": "Always 'assistant.stats'."})
    days = fields.Int(metadata={"description": "Aggregation window in days."})
    total_runs = fields.Int(metadata={"description": "Total runs in the window."})
    total_threads = fields.Int(
        metadata={"description": "Distinct threads with runs in the window."}
    )
    per_day = fields.List(
        fields.Dict(), metadata={"description": "Run counts per day."}
    )
    per_hour = fields.List(
        fields.Dict(), metadata={"description": "Run counts per hour for the last 24h."}
    )
    per_hour_of_day = fields.List(
        fields.Dict(),
        metadata={"description": "Run counts by hour of day (0-23) over the window."},
    )
    peak_minute = fields.Dict(
        allow_none=True,
        metadata={"description": "Minute with the most runs in the window."},
    )
    avg_per_minute = fields.Float(
        metadata={
            "description": "Average runs per active minute (minutes with at least one run)."
        }
    )
    avg_per_hour = fields.Float(
        metadata={
            "description": "Average runs per active hour (hours with at least one run)."
        }
    )
    peak_hour = fields.Dict(
        allow_none=True,
        metadata={"description": "Hour with the most runs in the window."},
    )

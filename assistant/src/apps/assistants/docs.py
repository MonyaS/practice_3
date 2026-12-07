from marshmallow import Schema, fields, validate, EXCLUDE
from pydantic_core._pydantic_core import ValidationError

from apps.assistants.enums import AssistantType
from apps.general.general_docs import ListModelRequest, ListResponseSchema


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
    parent_id = fields.Str(required=False, allow_none=True, load_default=None, metadata={
        "description": "Id of parent assistant"})
    alias = fields.Str(required=False, allow_none=True, load_default=None, metadata={
        "description": "Human-readable alias for the assistant. Can be used instead of assistant_id in API requests."})
    provider = fields.Str(required=True, metadata={
        "description": "Name of the provider that must execute requests. Can be openAi, gemini or LlamaAi (local model)"})
    model = fields.Str(required=True, metadata={
        "description": "ID of the model to use. You can use the List models API to see all of your available models, or see our Model overview for descriptions of them."})

    assistant_type = fields.Str(required=False, allow_none=True, load_default=None,
                                validate=validate.OneOf([t.value for t in AssistantType]),
                                metadata={
                                    "description": f"Type of the assistant. Allowed values: {[t.value for t in AssistantType]}. Defaults to null."})

    description = fields.Str(required=False, allow_none=True, metadata={
        "description": "The description of the assistant. The maximum length is 512 characters."})

    prompts = fields.List(fields.Nested(ThreadMessageSchema), required=True, metadata={
        "description": "The system instructions that the assistant uses. The maximum length is 256,000 characters."})

    metadata = fields.Dict(
        required=False,
        load_default={},
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars)."}
    )

    name = fields.Str(required=False, allow_none=True, metadata={
        "description": "The name of the assistant. The maximum length is 256 characters."})

    response_format = fields.Raw(required=False, allow_none=True, metadata={
        "description": "Specifies the format that the model must output. Can be 'auto', { 'type': 'json_object' }, or { 'type': 'json_schema', 'json_schema': {...} }."})

    temperature = fields.Float(required=False, allow_none=True, metadata={
        "description": "What sampling temperature to use (0–2). Defaults to 1. Higher = more random, lower = more focused."})

    tool_resources = fields.Dict(required=False,
                                 load_default={}, metadata={
            "description": "A set of resources used by the assistant's tools. E.g., file IDs for code_interpreter or vector store IDs for file_search."})

    tools = fields.List(fields.Raw(validate=tool_item_validator), required=False, metadata={
        "description": "A list of tools enabled on the assistant (max 128). Supported types: code_interpreter, file_search, function."})

    top_p = fields.Float(required=False, metadata={
        "description": "Nucleus sampling. The model considers tokens within the top_p probability mass. Defaults to 1."})
    max_completion_tokens = fields.Int(
        required=False, allow_none=True,
        validate=validate.Range(min=256, max=200000),
        metadata={
            "description": "Ceiling on the model's output tokens for this assistant. "
                           "Leave empty to use the service default (8192). Raise it for "
                           "reasoning models: they spend output tokens on thinking, and "
                           "with the default ceiling they run out before writing the answer."}
    )
    file_ids = fields.List(fields.Str(), required=False, metadata={
        "description": "A list of files that must be connected to assistant."})

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ModifyAssistantRequest(CreateAssistantRequest):
    provider = fields.Str(required=False, metadata={
        "description": "Name of the provider that must execute requests. Can be openAi, gemini or LlamaAi (local model)"})
    model = fields.Str(required=False, metadata={
        "description": "ID of the model to use. You can use the List models API to see all of your available models, or see our Model overview for descriptions of them."})
    alias = fields.Str(required=False, allow_none=True, metadata={
        "description": "Human-readable alias for the assistant. Can be used instead of assistant_id in API requests."})
    assistant_type = fields.Str(required=False, allow_none=True,
                                validate=validate.OneOf([t.value for t in AssistantType]),
                                metadata={
                                    "description": f"Type of the assistant. Allowed values: {[t.value for t in AssistantType]}."})
    metadata = fields.Dict(
        required=False,
        metadata={
            "description": "Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars)."}
    )
    tool_resources = fields.Dict(required=False, metadata={
        "description": "A set of resources used by the assistant's tools. E.g., file IDs for code_interpreter or vector store IDs for file_search."})
    prompts = fields.Raw(load_only=True, dump_only=True)
    parent_id = fields.Str(required=False, metadata={
        "description": "Id of parent assistant"})

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class CreateAssistantResponse(Schema):
    id = fields.Str(required=True, metadata={"description": "The identifier of the assistant."})
    alias = fields.Str(allow_none=True, metadata={"description": "Human-readable alias for the assistant."})
    parent_id = fields.Str(required=False, allow_none=True, load_default=None, metadata={
        "description": "Id of parent assistant"})
    object = fields.Str(required=True, metadata={"description": "The object type, which is always 'assistant'."})
    created_at = fields.Float(required=True,
                              metadata={"description": "The Unix timestamp when the assistant was created."})
    name = fields.Str(allow_none=True, metadata={"description": "The name of the assistant."})
    description = fields.Str(allow_none=True, metadata={"description": "The description of the assistant."})
    provider = fields.Str(required=True, metadata={
        "description": "Name of the provider that must execute requests. Can be openAi, gemini or LlamaAi (local model)"})
    model = fields.Str(required=True, metadata={"description": "ID of the model to use."})
    assistant_type = fields.Str(allow_none=True, metadata={
        "description": f"Type of the assistant. Allowed values: {[t.value for t in AssistantType]}."})
    instructions = fields.Str(allow_none=True,
                              metadata={"description": "The system instructions that the assistant uses."})
    tools = fields.List(fields.Dict(), metadata={"description": "A list of tools enabled on the assistant."})
    metadata = fields.Dict(metadata={"description": "Set of key-value pairs attached to the assistant."})
    max_completion_tokens = fields.Int(
        required=False, allow_none=True,
        validate=validate.Range(min=256, max=200000),
        metadata={
            "description": "Ceiling on the model's output tokens for this assistant. "
                           "Leave empty to use the service default (8192). Raise it for "
                           "reasoning models: they spend output tokens on thinking, and "
                           "with the default ceiling they run out before writing the answer."}
    )
    top_p = fields.Float(metadata={"description": "Nucleus sampling parameter."})
    temperature = fields.Float(metadata={"description": "Sampling temperature."})
    response_format = fields.Str(metadata={"description": "Response format specification."})


class AssistantsListRequest(ListModelRequest):
    search = fields.Str(required=False, allow_none=True, load_default=None,
                        metadata={"description": "Search assistants by name, alias or id (substring match)."})
    assistant_type = fields.Str(required=False, allow_none=True, load_default=None,
                                validate=validate.OneOf([t.value for t in AssistantType]),
                                metadata={
                                    "description": f"Filter assistants by type. Allowed values: {[t.value for t in AssistantType]}."})


class AssistantsListSchema(ListResponseSchema):
    """List of assistants with pagination."""
    data = fields.List(fields.Nested(CreateAssistantResponse), required=True)


class AssistantStatsRequest(Schema):
    days = fields.Int(
        required=False,
        load_default=7,
        metadata={"description": "Aggregation window in days (default 7)."}
    )

    class Meta:
        unknown = EXCLUDE


class AssistantStatsResponse(Schema):
    object = fields.Str(metadata={"description": "Always 'assistant.stats'."})
    days = fields.Int(metadata={"description": "Aggregation window in days."})
    total_runs = fields.Int(metadata={"description": "Total runs in the window."})
    total_threads = fields.Int(metadata={"description": "Distinct threads with runs in the window."})
    per_day = fields.List(fields.Dict(), metadata={"description": "Run counts per day."})
    per_hour = fields.List(fields.Dict(), metadata={"description": "Run counts per hour for the last 24h."})
    per_hour_of_day = fields.List(fields.Dict(), metadata={"description": "Run counts by hour of day (0-23) over the window."})
    peak_minute = fields.Dict(allow_none=True, metadata={"description": "Minute with the most runs in the window."})
    avg_per_minute = fields.Float(metadata={"description": "Average runs per active minute (minutes with at least one run)."})
    avg_per_hour = fields.Float(metadata={"description": "Average runs per active hour (hours with at least one run)."})
    peak_hour = fields.Dict(allow_none=True, metadata={"description": "Hour with the most runs in the window."})

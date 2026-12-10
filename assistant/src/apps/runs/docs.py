from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue, StringConstraints

from apps.general.general_docs import (
    ApiModel,
    ListResponseSchema,
    MetadataKey,
    ResponseFormatSchema,
    ToolChoiceSchema,
    TruncationStrategySchema,
)
from apps.messages.docs import MessageSchema
from apps.threads.docs import CreateTreadSchema

JsonDict = dict[str, JsonValue]


class ConfirmRunSchema(ApiModel):
    approve: bool = Field(
        description="true: execute the pending side-effect action; false: decline it."
    )


class CreateRunSchema(ApiModel):
    assistant_id: str = Field(
        description="The ID of the assistant to use to execute this run."
    )
    additional_instructions: str | None = Field(
        default=None,
        description="Appends additional instructions at the end of the run.",
    )
    additional_messages: list[MessageSchema] | None = Field(
        default=None, description="Additional messages to prepend to the thread."
    )
    instructions: str | None = Field(
        default=None, description="Overrides the instructions of the assistant."
    )
    max_completion_tokens: int | None = Field(
        default=None,
        description="Max number of completion tokens allowed across the run.",
    )
    max_prompt_tokens: int | None = Field(
        default=None, description="Max number of prompt tokens allowed across the run."
    )
    metadata: JsonDict = Field(
        default_factory=dict, description="Used to format prompt before invoke."
    )
    language: str | None = Field(
        default=None, description="Specify some language for thread."
    )
    model: str | None = Field(
        default=None, description="Optional override of the model ID."
    )
    parallel_tool_calls: bool = Field(
        default=True, description="Enable parallel function calling (default: true)."
    )
    reasoning_effort: Literal["minimal", "low", "medium", "high"] | None = Field(
        default=None, description="Constrains reasoning effort for reasoning models."
    )
    response_format: ResponseFormatSchema | None = Field(
        default=None,
        description="Specifies structured output format (auto, json_schema, json_object).",
    )
    stream: bool | None = Field(
        default=None, description="Whether to return SSE stream of run events."
    )
    temperature: float | None = Field(
        default=None, ge=0, le=2, description="Sampling temperature (0–2, default 1)."
    )
    tool_choice: ToolChoiceSchema | None = Field(
        default=None, description="Controls which tool(s) are called by the model."
    )
    tools: list[JsonDict] | None = Field(
        default=None,
        description="Optional override of the assistant’s tools for this run.",
    )
    top_p: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Nucleus sampling parameter (0–1, default 1).",
    )
    truncation_strategy: TruncationStrategySchema | None = Field(
        default=None,
        description="Thread truncation strategy for controlling context window.",
    )


class CreateAndRunSchema(ApiModel):
    assistant_id: str = Field(
        description="The ID of the assistant to use to execute this run."
    )
    thread: CreateTreadSchema | None = Field(
        default=None, description="Thread configuration for the new thread."
    )
    model: str | None = Field(
        default=None, description="Optional override of the model ID."
    )
    instructions: str | None = Field(
        default=None, description="Overrides the instructions of the assistant."
    )
    language: str | None = Field(
        default=None, description="Specify some language for thread."
    )
    tools: list[JsonDict] | None = Field(
        default=None,
        description="Optional override of the assistant's tools for this run.",
    )
    metadata: JsonDict = Field(
        default_factory=dict, description="Used to format prompt before invoke."
    )
    temperature: float | None = Field(
        default=None, ge=0, le=2, description="Sampling temperature (0–2, default 1)."
    )
    top_p: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Nucleus sampling parameter (0–1, default 1).",
    )
    response_format: ResponseFormatSchema | None = Field(
        default=None,
        description="Specifies structured output format (auto, json_schema, json_object).",
    )
    tool_choice: ToolChoiceSchema | None = Field(
        default=None, description="Controls which tool(s) are called by the model."
    )
    parallel_tool_calls: bool = Field(
        default=True, description="Enable parallel function calling (default: true)."
    )
    truncation_strategy: TruncationStrategySchema | None = Field(
        default=None,
        description="Thread truncation strategy for controlling context window.",
    )
    max_prompt_tokens: int | None = Field(
        default=None, description="Max number of prompt tokens allowed across the run."
    )
    max_completion_tokens: int | None = Field(
        default=None,
        description="Max number of completion tokens allowed across the run.",
    )


class ModifyRunRequest(ApiModel):
    metadata: (
        dict[MetadataKey, Annotated[str, StringConstraints(max_length=512)]] | None
    ) = Field(
        default=None,
        description="Set of 16 key-value pairs that can be attached to an object. Keys are strings with a maximum length of 64 characters. Values are strings with a maximum length of 512 characters.",
    )


class RunResponse(BaseModel):
    id: str = Field(description="The identifier of the run")
    object: str = Field(description="The object type, which is always 'thread.run'")
    created_at: int = Field(description="The Unix timestamp when the run was created")
    assistant_id: str = Field(description="The ID of the assistant used for this run")
    thread_id: str = Field(description="The ID of the thread that was executed on")
    status: Literal[
        "queued",
        "in_progress",
        "requires_action",
        "cancelling",
        "cancelled",
        "failed",
        "completed",
        "expired",
    ] = Field(description="The status of the run")
    started_at: int | None = Field(
        default=None, description="The Unix timestamp when the run was started"
    )
    expires_at: int | None = Field(
        default=None, description="The Unix timestamp when the run expires"
    )
    cancelled_at: int | None = Field(
        default=None, description="The Unix timestamp when the run was cancelled"
    )
    failed_at: int | None = Field(
        default=None, description="The Unix timestamp when the run failed"
    )
    completed_at: int | None = Field(
        default=None, description="The Unix timestamp when the run completed"
    )
    last_error: JsonDict | None = Field(
        default=None, description="The last error associated with this run"
    )
    model: str = Field(description="The model that the assistant used for this run")
    instructions: str | None = Field(
        default=None,
        description="The instructions that the assistant used for this run",
    )
    incomplete_details: JsonDict | None = Field(
        default=None, description="Details on why the run is incomplete"
    )
    tools: list[JsonDict] = Field(
        default_factory=list,
        description="The list of tools that the assistant used for this run",
    )
    metadata: JsonDict = Field(
        default_factory=dict,
        description="Set of key-value pairs attached to this object",
    )
    usage: JsonDict | None = Field(
        default=None, description="Usage statistics for the completion request"
    )
    temperature: float | None = Field(
        default=None, description="The sampling temperature used for this run"
    )
    top_p: float | None = Field(
        default=None, description="The nucleus sampling value used for this run"
    )
    max_prompt_tokens: int | None = Field(
        default=None,
        description="The maximum number of prompt tokens specified for this run",
    )
    max_completion_tokens: int | None = Field(
        default=None,
        description="The maximum number of completion tokens specified for this run",
    )
    truncation_strategy: TruncationStrategySchema | None = Field(
        default=None, description="The truncation strategy to use for the thread"
    )
    response_format: str | None = Field(
        default=None, description="The response format of the tool"
    )
    tool_choice: str | None = Field(
        default=None, description="The tool choice for this run"
    )
    parallel_tool_calls: bool = Field(
        default=True,
        description="Whether to enable parallel function calling during tool use",
    )


class RunsListSchema(ListResponseSchema):
    """List of runs with pagination."""

    data: list[RunResponse]  # type: ignore[assignment]

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, JsonValue

from apps.general.general_docs import ApiModel, ListModelRequest, ListResponseSchema

ALLOWED_PROVIDERS = ("openai", "gemini", "anthropic")


def provider_validator(value: str) -> str:
    if value.lower() not in ALLOWED_PROVIDERS:
        raise ValueError(
            f"provider must be one of {list(ALLOWED_PROVIDERS)} (case-insensitive)"
        )
    return value


Provider = Annotated[str, AfterValidator(provider_validator)]
# A tool is a name (str) or an OpenAI-shaped dict.
ToolItem = str | dict[str, JsonValue]

MAX_COMPLETION_TOKENS_DESCRIPTION = (
    "Ceiling on the model's output tokens for this assistant. "
    "Leave empty to use the service default (8192). Raise it for "
    "reasoning models: they spend output tokens on thinking, and "
    "with the default ceiling they run out before writing the answer."
)
RATE_LIMIT_DESCRIPTION = (
    "Chat requests per minute allowed for this assistant. "
    "Leave empty to use the service default (RATE_LIMIT_PER_MIN)."
)
DAILY_BUDGET_DESCRIPTION = (
    "Daily spend limit (USD, UTC day) for this assistant. "
    "Leave empty to use the service default (DAILY_BUDGET_USD)."
)


class ThreadMessageSchema(ApiModel):
    language: str
    text: str


class AssistantFields(ApiModel):
    """Fields shared by create and modify: all optional here, `CreateAssistantRequest` tightens some."""

    alias: str | None = Field(
        default=None,
        description="Human-readable alias for the assistant. Can be used instead of assistant_id in API requests.",
    )
    description: str | None = Field(
        default=None,
        description="The description of the assistant. The maximum length is 512 characters.",
    )
    metadata: dict[str, JsonValue] | None = Field(
        default=None,
        description="Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars).",
    )
    name: str | None = Field(
        default=None,
        description="The name of the assistant. The maximum length is 256 characters.",
    )
    response_format: JsonValue = Field(
        default=None,
        description="Specifies the format that the model must output. Can be 'auto', { 'type': 'json_object' }, or { 'type': 'json_schema', 'json_schema': {...} }.",
    )
    temperature: float | None = Field(
        default=None,
        description="What sampling temperature to use (0–2). Defaults to 1. Higher = more random, lower = more focused.",
    )
    tool_resources: dict[str, JsonValue] | None = Field(
        default=None,
        description="A set of resources used by the assistant's tools. E.g., file IDs for code_interpreter or vector store IDs for file_search.",
    )
    tools: list[ToolItem] | None = Field(
        default=None,
        description="A list of tools enabled on the assistant (max 128). Supported types: code_interpreter, file_search, function.",
    )
    top_p: float | None = Field(
        default=None,
        description="Nucleus sampling. The model considers tokens within the top_p probability mass. Defaults to 1.",
    )
    max_completion_tokens: int | None = Field(
        default=None, ge=256, le=200000, description=MAX_COMPLETION_TOKENS_DESCRIPTION
    )
    rate_limit_per_min: int | None = Field(
        default=None, ge=1, description=RATE_LIMIT_DESCRIPTION
    )
    daily_budget_usd: float | None = Field(
        default=None, ge=0, description=DAILY_BUDGET_DESCRIPTION
    )


class CreateAssistantRequest(AssistantFields):
    provider: Provider = Field(
        description="LLM provider: openai, gemini or anthropic (case-insensitive)."
    )
    model: str = Field(
        description="ID of the model to use. You can use the List models API to see all of your available models, or see our Model overview for descriptions of them."
    )
    prompts: list[ThreadMessageSchema] = Field(
        description="The system instructions that the assistant uses. The maximum length is 256,000 characters."
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict,
        description="Set of 16 key-value pairs that can be attached to an object. Keys are strings (max 64 chars), values are strings (max 512 chars).",
    )
    tool_resources: dict[str, JsonValue] = Field(
        default_factory=dict,
        description="A set of resources used by the assistant's tools. E.g., file IDs for code_interpreter or vector store IDs for file_search.",
    )


class ModifyAssistantRequest(AssistantFields):
    """Only the fields the client sent are updated (`prompts` are managed through the prompts endpoints)."""

    provider: Provider | None = Field(
        default=None,
        description="LLM provider: openai, gemini or anthropic (case-insensitive).",
    )
    model: str | None = Field(default=None, description="ID of the model to use.")


class CreateAssistantResponse(BaseModel):
    id: str = Field(description="The identifier of the assistant.")
    alias: str | None = Field(
        default=None, description="Human-readable alias for the assistant."
    )
    object: str = Field(description="The object type, which is always 'assistant'.")
    created_at: float = Field(
        description="The Unix timestamp when the assistant was created."
    )
    name: str | None = Field(default=None, description="The name of the assistant.")
    description: str | None = Field(
        default=None, description="The description of the assistant."
    )
    provider: str = Field(
        description="LLM provider: openai, gemini or anthropic (case-insensitive)."
    )
    model: str = Field(description="ID of the model to use.")
    instructions: str | None = Field(
        default=None, description="The system instructions that the assistant uses."
    )
    tools: list[ToolItem] = Field(
        default_factory=list, description="A list of tools enabled on the assistant."
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict,
        description="Set of key-value pairs attached to the assistant.",
    )
    max_completion_tokens: int | None = Field(
        default=None, description=MAX_COMPLETION_TOKENS_DESCRIPTION
    )
    rate_limit_per_min: int | None = Field(
        default=None, description=RATE_LIMIT_DESCRIPTION
    )
    daily_budget_usd: float | None = Field(
        default=None, description=DAILY_BUDGET_DESCRIPTION
    )
    top_p: float | None = Field(default=None, description="Nucleus sampling parameter.")
    temperature: float | None = Field(default=None, description="Sampling temperature.")
    response_format: str | None = Field(
        default=None, description="Response format specification."
    )


class AssistantsListRequest(ListModelRequest):
    search: str | None = Field(
        default=None,
        description="Search assistants by name, alias or id (substring match).",
    )


class AssistantsListSchema(ListResponseSchema):
    """List of assistants with pagination."""

    data: list[CreateAssistantResponse]  # type: ignore[assignment]


class AssistantStatsRequest(ApiModel):
    days: int = Field(default=7, description="Aggregation window in days (default 7).")


class AssistantStatsResponse(BaseModel):
    object: str = Field(description="Always 'assistant.stats'.")
    days: int = Field(description="Aggregation window in days.")
    total_runs: int = Field(description="Total runs in the window.")
    total_threads: int = Field(description="Distinct threads with runs in the window.")
    per_day: list[dict[str, JsonValue]] = Field(description="Run counts per day.")
    per_hour: list[dict[str, JsonValue]] = Field(
        description="Run counts per hour for the last 24h."
    )
    per_hour_of_day: list[dict[str, JsonValue]] = Field(
        description="Run counts by hour of day (0-23) over the window."
    )
    peak_minute: dict[str, JsonValue] | None = Field(
        default=None, description="Minute with the most runs in the window."
    )
    avg_per_minute: float = Field(
        description="Average runs per active minute (minutes with at least one run)."
    )
    avg_per_hour: float = Field(
        description="Average runs per active hour (hours with at least one run)."
    )
    peak_hour: dict[str, JsonValue] | None = Field(
        default=None, description="Hour with the most runs in the window."
    )

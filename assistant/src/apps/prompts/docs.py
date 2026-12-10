from __future__ import annotations

from pydantic import BaseModel, Field, JsonValue

from apps.general.general_docs import ApiModel, ListModelRequest, ListResponseSchema

JsonDict = dict[str, JsonValue]


class PromptSchemaListItem(BaseModel):
    prompt_id: str = Field(description="Uniq id of the prompt.")
    assistant_id: str = Field(description="Uniq od of the assistant.")
    text: str = Field(description="Prompt text.")
    language: str = Field(description="Language code for the prompt.")
    metadata: JsonDict = Field(
        default_factory=dict, description="Set of up to 16 key-value metadata pairs."
    )


class PromptSchema(ApiModel):
    text: str = Field(description="Prompt text.")
    language: str = Field(description="Language code for the prompt.")
    metadata: JsonDict = Field(
        default_factory=dict, description="Set of up to 16 key-value metadata pairs."
    )


class ListPromptsSchema(ListModelRequest):
    assistant_id: str | None = Field(
        default=None, description="Filter prompt by the assistant ID."
    )


class ModifyPromptRequest(ApiModel):
    text: str = Field(description="Prompt text.")
    language: str | None = Field(
        default=None, description="Language code for the prompt."
    )
    metadata: JsonDict = Field(
        default_factory=dict, description="Set of up to 16 key-value metadata pairs."
    )


class PromptsListSchema(ListResponseSchema):
    """List of prompts with pagination."""

    data: list[PromptSchemaListItem]  # type: ignore[assignment]


class PromptVariableSchema(ApiModel):
    name: str = Field(
        description="Placeholder name used in prompts, e.g. 'company_address' for {company_address}."
    )
    value: str = Field(description="Default value substituted into prompts.")


class PromptVariableResponse(BaseModel):
    object: str = Field(description="Object type.")
    name: str = Field(description="Placeholder name.")
    value: str = Field(description="Default value.")


class PromptVariablesListSchema(BaseModel):
    object: str = Field(description="Object type (list).")
    data: list[PromptVariableResponse] = Field(description="Prompt variables.")

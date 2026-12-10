from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

# Dict keys of user metadata: at most 64 characters.
MetadataKey = Annotated[str, StringConstraints(max_length=64)]


def clean(value: JsonValue | BaseModel | list) -> JsonValue:
    """Plain data for the (unchanged) business logic, shaped like marshmallow's `load()` output.

    A field the client did not send and that has no real default (None) is absent from the dict;
    a field with a non-None default (`{}`, `True`, `0`, `"desc"`) is present; an explicit `null` is kept.
    Business code relies on that (`data.get("model", assistant.model)`, `"metadata" in data`...).
    """
    if isinstance(value, BaseModel):
        return {
            name: clean(getattr(value, name))
            for name in type(value).model_fields
            if name in value.model_fields_set or getattr(value, name) is not None
        }
    if isinstance(value, list):
        return [clean(item) for item in value]
    return value


class ApiModel(BaseModel):
    """Base of every request schema: unknown fields are ignored (marshmallow's `unknown = EXCLUDE`)."""

    model_config = ConfigDict(extra="ignore")

    def to_data(self) -> dict:
        data = clean(self)
        assert isinstance(data, dict)
        return data


class ToolResourcesSchema(ApiModel):
    code_interpreter: list[str] | None = Field(
        default=None, description="List of file IDs for the code_interpreter tool."
    )
    file_search: list[str] | None = Field(
        default=None, description="List of resource IDs for the file_search tool."
    )


class ResponseFormatSchema(ApiModel):
    type: Literal["auto", "json_schema", "json_object"] = Field(
        description="Response format type."
    )
    json_schema: dict[str, JsonValue] = Field(
        default_factory=dict,
        description="JSON schema for structured outputs (if type=json_schema).",
    )


class TruncationStrategySchema(ApiModel):
    type: str = Field(description="Type of truncation strategy.")
    max_tokens: int | None = Field(default=None, description="Max tokens to keep.")


class ToolChoiceFunctionSchema(ApiModel):
    name: str


class ToolChoiceSchema(ApiModel):
    type: Literal["none", "auto", "required", "file_search", "function"]
    function: ToolChoiceFunctionSchema | None = None


class ListModelRequest(ApiModel):
    after: int | None = Field(
        default=None,
        description="A cursor for use in pagination. `after` defines your place in the list.",
    )
    before: int | None = Field(
        default=None,
        description="A cursor for use in pagination. `before` defines your place in the list.",
    )
    offset: int = Field(default=0, description="Offset for pagination request.")
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="A limit on the number of objects to be returned. Limit can range between 1 and 100, and the default is 20.",
    )
    order: Literal["asc", "desc"] = Field(
        default="desc",
        description="Sort order by the created_at timestamp of the objects.",
    )


class ListResponseSchema(BaseModel):
    """General schema for paginated list responses."""

    object: str = Field(description="The object type, which is always 'list'.")
    data: list[dict[str, JsonValue]] = Field(description="List of items.")
    limit: int = Field(description="The limit applied to the request.")
    offset: int = Field(description="The offset applied to the request.")
    total: int = Field(description="Total number of items available.")


class ObjectDeletedSchema(BaseModel):
    id: str
    object: str
    deleted: bool

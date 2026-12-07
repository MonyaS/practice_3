from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from apps.knowledge_base.models import KNOWLEDGE_BASE_NAME_PATTERN


class ListKnowledgeBasesRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    external_id: Optional[str] = Field(
        default=None, description="External id of the knowledge base (provided by the calling service)."
    )


class CreateKnowledgeBaseRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(
        ...,
        min_length=1,
        max_length=64,
        pattern=KNOWLEDGE_BASE_NAME_PATTERN,
        description="Unique knowledge base name used to address its vector database. "
        "Lowercase letters, digits, '_' and '-'; must start with a letter.",
    )
    description: Optional[str] = Field(default=None, description="Knowledge base description.")
    external_id: Optional[str] = Field(
        default=None, max_length=100, description="External id of the knowledge base (provided by the calling service)."
    )


class KnowledgeBaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    knowledge_base_id: str = Field(..., description="Knowledge base identifier (UUID).")
    name: str = Field(..., description="Unique knowledge base name used to address its vector database.")
    description: Optional[str] = Field(default=None, description="Knowledge base description.")
    external_id: Optional[str] = Field(
        default=None, description="External id of the knowledge base (provided by the calling service)."
    )
    created_at: Optional[str] = Field(default=None, description="Creation timestamp (ISO 8601).")
    updated_at: Optional[str] = Field(default=None, description="Last update timestamp (ISO 8601).")


class KnowledgeBasesListSchema(BaseModel):
    object: str = Field(..., description="Always 'list'.")
    data: list[KnowledgeBaseSchema]


class ObjectDeletedSchema(BaseModel):
    deleted: bool

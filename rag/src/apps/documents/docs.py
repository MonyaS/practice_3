from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

METADATA_DESCRIPTION = (
    "Document metadata stored in PostgreSQL (JSONB). 'title', 'version', 'updated' and 'source' are "
    "also written into the indexed text as a header: '{title} (v{version}, оновлено {updated}) — {source}'."
)


class CreateDocumentItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    external_id: Optional[str] = Field(
        default=None,
        description="Stable external document identifier. A document with the same external_id "
        "in the knowledge base is updated instead of duplicated.",
    )
    content: str = Field(..., min_length=1, description="Raw document text (markdown / plain).")
    metadata: Optional[dict] = Field(default=None, description=METADATA_DESCRIPTION)


class CreateDocumentsRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    documents: list[CreateDocumentItem] = Field(
        ..., min_length=1, description="Documents to add. Each is embedded and stored synchronously."
    )


class UpdateDocumentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: str = Field(..., min_length=1, description="New raw document text.")
    metadata: Optional[dict] = Field(default=None, description=METADATA_DESCRIPTION)


class DocumentIngestSchema(BaseModel):
    doc_id: str = Field(..., description="Document identifier (UUID).")
    status: str = Field(..., description="done")
    chunks_count: int = Field(..., description="Number of chunks stored in the vector table.")
    unchanged: bool = Field(..., description="True when the text and header were already indexed (no-op).")


class DocumentsIngestedSchema(BaseModel):
    documents: list[DocumentIngestSchema] = Field(..., description="One entry per submitted document.")


class DocumentSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    doc_id: str = Field(..., description="Document identifier (UUID).")
    knowledge_base_id: str = Field(..., description="Owning knowledge base identifier.")
    external_id: Optional[str] = Field(default=None, description="External document identifier.")
    source: Optional[str] = Field(default=None, description="Document source (url / path), if any.")
    status: str = Field(..., description="pending | done | failed")
    error: Optional[str] = Field(default=None, description="Error text when status is 'failed'.")
    chunks_count: int = Field(..., description="Number of chunks stored in the vector table.")
    metadata: Optional[dict] = Field(default=None, description="Arbitrary document metadata.")
    created_at: Optional[str] = Field(default=None, description="Creation timestamp (ISO 8601).")
    updated_at: Optional[str] = Field(default=None, description="Last update timestamp (ISO 8601).")


class DocumentsListSchema(BaseModel):
    object: str = Field(..., description="Always 'list'.")
    data: list[DocumentSchema]


class DocumentDeletedSchema(BaseModel):
    doc_id: str = Field(..., description="Document identifier (UUID).")
    deleted: bool

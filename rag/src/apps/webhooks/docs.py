from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class WebhookCollection(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1, description="CMS collection id; matched against knowledge_base.external_id.")
    name: Optional[str] = Field(default=None, description="Human readable collection name.")


class WebhookDocumentModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1, description="External id of the record.")
    urlId: Optional[str] = Field(default=None, description="Short url id of the record.")
    url: Optional[str] = Field(default=None, description="External url of the record.")
    title: Optional[str] = Field(default=None, description="Title of the record.")
    text: Optional[str] = Field(default=None, description="Raw record text. Required for upsert.")
    summary: Optional[str] = Field(default=None, description="Short summary of the record.")
    language: Optional[str] = Field(default=None, description="Record language.")
    collection: Optional[WebhookCollection] = Field(default=None, description="Collection the record belongs to.")
    breadcrumbs: List[str] = Field(default_factory=list, description="Parent titles, from root to the record.")
    createdAt: Optional[str] = Field(default=None, description="Time when the record was created.")
    updatedAt: Optional[str] = Field(default=None, description="Time when the record was updated.")
    publishedAt: Optional[str] = Field(default=None, description="Time when the record was published.")
    version: Optional[int] = Field(default=None, description="Record version.")
    contentHash: Optional[str] = Field(default=None, description="Hash of the record content.")


class WebhookPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1, description="External id of the record; matched against document.external_id.")
    model: Optional[WebhookDocumentModel] = Field(default=None, description="Record itself. Absent on removal.")
    reason: Optional[str] = Field(default=None, description="Why the record was removed.")
    version: Optional[int] = Field(default=None, description="Record version at removal.")
    removedAt: Optional[str] = Field(default=None, description="Time when the record was removed.")


class UpdateDocumentWebhookRequest(BaseModel):
    """Payload of a CMS webhook, e.g.:

    {
      "id": "8b718998-ac9d-4bb8-afea-f4b569882aad",
      "event": "rag.upsert",
      "actorId": "2c8e297e-9522-46c5-935e-c2fc0cba1bf7",
      "webhookSubscriptionId": "783c1896-4d53-49d4-89e2-50418db24de0",
      "createdAt": "2026-10-20T08:14:43.567Z",
      "payload": {
        "id": "68f6eab2-15c9-4ba5-967d-b76d92d10761",
        "model": {
          "id": "68f6eab2-15c9-4ba5-967d-b76d92d10761",
          "urlId": "J2DX2KdMQp",
          "url": "https://localhost:3000/doc/rag-test-stattya-J2DX2KdMQp",
          "title": "RAG тест — стаття",
          "text": "# Терміни доставки\n\nДоставка з Китаю триває 14 днів.",
          "summary": null,
          "language": null,
          "collection": { "id": "0357b512-…", "name": "Показники результативності" },
          "breadcrumbs": ["RAG тест — батько"],
          "createdAt": "2026-10-20T08:14:08.139Z",
          "updatedAt": "2026-10-20T08:14:43.519Z",
          "publishedAt": "2026-10-20T08:14:08.187Z",
          "version": 1792484083519,
          "contentHash": "sha256:0cbeab9dd9e3…"
        }
      }
    }

    Removal (`rag.delete` / `rag.remove`) carries no model:

    {
      "id": "d47b1dac-932b-4d3f-b020-84e4c43aa28f",
      "event": "rag.remove",
      "actorId": "2c8e297e-9522-46c5-935e-c2fc0cba1bf7",
      "webhookSubscriptionId": "783c1896-4d53-49d4-89e2-50418db24de0",
      "createdAt": "2026-10-20T08:14:53.754Z",
      "payload": {
        "id": "68f6eab2-15c9-4ba5-967d-b76d92d10761",
        "model": null,
        "reason": "unflagged",
        "version": 1792484093726,
        "removedAt": "2026-10-20T08:14:53.726Z"
      }
    }

    Routing: the webhook touches only knowledge bases whose `external_id` equals
    `payload.model.collection.id` (a knowledge base mirrors one CMS collection). Inside those
    knowledge bases the document is matched by its `external_id` == `payload.id`. On removal
    the model is absent, so every knowledge base is searched.
    """

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1, description="Event id.")
    event: Literal["rag.upsert", "rag.delete", "rag.remove"] = Field(..., description="What happened in the CMS.")
    actorId: Optional[str] = Field(default=None, description="Id of the user who triggered the event.")
    webhookSubscriptionId: Optional[str] = Field(default=None, description="Id of the webhook subscription.")
    createdAt: Optional[str] = Field(default=None, description="Time when the event was created.")
    payload: WebhookPayload = Field(..., description="Event payload.")


class DocumentWebhookSchema(BaseModel):
    status: str = Field(..., description="Status for the webhook.")
    knowledge_base_count: int = Field(..., description="Knowledge bases where the document was updated or removed.")

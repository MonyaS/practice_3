from __future__ import annotations

import pytest
from pydantic import ValidationError

from apps.documents.docs import CreateDocumentItem, CreateDocumentsRequest, UpdateDocumentRequest
from apps.knowledge_base.docs import CreateKnowledgeBaseRequest
from apps.search.docs import SearchRequest
from apps.webhooks.docs import UpdateDocumentWebhookRequest


def test_search_request_defaults():
    data = SearchRequest(query="hello")
    assert data.limit == 5
    assert data.score_threshold == 0.51
    assert not hasattr(data, "rerank")


def test_search_request_requires_query():
    with pytest.raises(ValidationError):
        SearchRequest()
    with pytest.raises(ValidationError):
        SearchRequest(query="")


def test_search_request_limits_query_length():
    # the whole query is embedded: bounded to keep the request small
    assert SearchRequest(query="x" * 8000).query
    with pytest.raises(ValidationError):
        SearchRequest(query="x" * 8001)


def test_search_request_ignores_unknown_fields():
    data = SearchRequest.model_validate({"query": "q", "hacker_field": 1})
    assert not hasattr(data, "hacker_field")


def test_create_knowledge_base_request_has_no_mode():
    assert "mode" not in CreateKnowledgeBaseRequest.model_fields
    # a client still sending `mode` is tolerated (unknown fields are ignored), not stored
    data = CreateKnowledgeBaseRequest.model_validate({"name": "kb", "mode": "external"})
    assert not hasattr(data, "mode")


@pytest.mark.parametrize("name", ["site-pages", "a1_b", "a"])
def test_create_knowledge_base_request_accepts_valid_names(name):
    assert CreateKnowledgeBaseRequest(name=name).name == name


@pytest.mark.parametrize("name", ["Site", "1abc", "a.b", "кирилиця", "", "a" * 65])
def test_create_knowledge_base_request_rejects_invalid_names(name):
    with pytest.raises(ValidationError):
        CreateKnowledgeBaseRequest(name=name)


def test_create_knowledge_base_request_external_id_optional():
    knowledge_base = CreateKnowledgeBaseRequest(name="t")
    assert knowledge_base.external_id is None
    assert knowledge_base.description is None
    assert CreateKnowledgeBaseRequest(name="t", external_id="cms-col").external_id == "cms-col"


def test_create_request_excludes_unknown_fields():
    data = CreateDocumentsRequest.model_validate(
        {"documents": [{"content": "x", "hacker_field": 1}], "hacker_field": 2}
    )
    assert "hacker_field" not in data.model_dump()
    assert "hacker_field" not in data.documents[0].model_dump()
    assert data.documents[0].content == "x"


def test_create_request_requires_at_least_one_document():
    with pytest.raises(ValidationError):
        CreateDocumentsRequest(documents=[])
    with pytest.raises(ValidationError):
        CreateDocumentsRequest()


def test_documents_take_content_only_no_file_url():
    assert UpdateDocumentRequest(content="x", metadata={"title": "T"}).metadata == {"title": "T"}
    for model in (UpdateDocumentRequest, CreateDocumentItem):
        assert "file_url" not in model.model_fields
        with pytest.raises(ValidationError):
            model.model_validate({})
        with pytest.raises(ValidationError):
            model.model_validate({"content": ""})


UPSERT_WEBHOOK = {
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
            "summary": None,
            "language": None,
            "collection": {"id": "0357b512-1111-2222-3333-444455556666", "name": "Показники результативності"},
            "breadcrumbs": ["RAG тест — батько"],
            "createdAt": "2026-10-20T08:14:08.139Z",
            "updatedAt": "2026-10-20T08:14:43.519Z",
            "publishedAt": "2026-10-20T08:14:08.187Z",
            "version": 1792484083519,
            "contentHash": "sha256:0cbeab9dd9e3",
        },
    },
}

REMOVE_WEBHOOK = {
    "id": "d47b1dac-932b-4d3f-b020-84e4c43aa28f",
    "event": "rag.remove",
    "actorId": "2c8e297e-9522-46c5-935e-c2fc0cba1bf7",
    "webhookSubscriptionId": "783c1896-4d53-49d4-89e2-50418db24de0",
    "createdAt": "2026-10-20T08:14:53.754Z",
    "payload": {
        "id": "68f6eab2-15c9-4ba5-967d-b76d92d10761",
        "model": None,
        "reason": "unflagged",
        "version": 1792484093726,
        "removedAt": "2026-10-20T08:14:53.726Z",
    },
}


def test_webhook_request_parses_upsert_payload():
    data = UpdateDocumentWebhookRequest.model_validate(UPSERT_WEBHOOK)
    record = data.payload.model
    assert data.event == "rag.upsert"
    assert data.payload.id == "68f6eab2-15c9-4ba5-967d-b76d92d10761"
    assert record.collection.id == "0357b512-1111-2222-3333-444455556666"
    assert record.collection.name == "Показники результативності"
    assert record.text.startswith("# Терміни доставки")
    assert record.breadcrumbs == ["RAG тест — батько"]
    assert record.version == 1792484083519
    assert record.summary is None and record.language is None


def test_webhook_request_parses_removal_payload():
    data = UpdateDocumentWebhookRequest.model_validate(REMOVE_WEBHOOK)
    assert data.event == "rag.remove"
    assert data.payload.model is None
    assert data.payload.reason == "unflagged"
    assert data.payload.removedAt == "2026-10-20T08:14:53.726Z"


def test_webhook_request_event_literal():
    for event in ("rag.upsert", "rag.delete", "rag.remove"):
        assert UpdateDocumentWebhookRequest.model_validate({**REMOVE_WEBHOOK, "event": event}).event == event
    with pytest.raises(ValidationError):
        UpdateDocumentWebhookRequest.model_validate({**REMOVE_WEBHOOK, "event": "rag.rename"})


def test_webhook_request_requires_event_and_ids():
    with pytest.raises(ValidationError):
        UpdateDocumentWebhookRequest.model_validate({k: v for k, v in REMOVE_WEBHOOK.items() if k != "event"})
    with pytest.raises(ValidationError):
        UpdateDocumentWebhookRequest.model_validate({k: v for k, v in REMOVE_WEBHOOK.items() if k != "payload"})
    with pytest.raises(ValidationError):
        UpdateDocumentWebhookRequest.model_validate({**REMOVE_WEBHOOK, "payload": {"id": ""}})


def test_webhook_request_model_optional_and_extra_ignored():
    data = UpdateDocumentWebhookRequest.model_validate(
        {**REMOVE_WEBHOOK, "unknown": True, "payload": {"id": "1", "unknown": True}}
    )
    assert data.payload.model is None
    assert "unknown" not in data.model_dump()
    assert "unknown" not in data.payload.model_dump()


def test_response_schemas_expose_knowledge_base_id():
    from types import SimpleNamespace

    from apps.documents.docs import DocumentSchema
    from apps.knowledge_base.docs import KnowledgeBaseSchema
    from apps.search.docs import SearchResponseSchema
    from apps.webhooks.docs import DocumentWebhookSchema

    kb = KnowledgeBaseSchema.model_validate(SimpleNamespace(knowledge_base_id="kb-1", name="n"))
    assert kb.knowledge_base_id == "kb-1"
    assert "mode" not in KnowledgeBaseSchema.model_fields
    assert list(SearchResponseSchema.model_fields) == ["result"]
    document = DocumentSchema.model_validate(
        SimpleNamespace(doc_id="d", knowledge_base_id="kb-1", status="done", chunks_count=1)
    )
    assert document.knowledge_base_id == "kb-1"
    assert DocumentWebhookSchema(status="Ok.", knowledge_base_count=2).knowledge_base_count == 2
    assert "task_id" not in KnowledgeBaseSchema.model_fields and "task_id" not in DocumentSchema.model_fields


def test_chunk_metadata_columns_use_knowledge_base_id():
    from apps.documents.vector_search_services.vector_storage_service import METADATA_COLUMNS

    assert "knowledge_base_id" in METADATA_COLUMNS and "task_id" not in METADATA_COLUMNS

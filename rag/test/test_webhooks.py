from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from apps.documents.ingest_service import IngestResult
from apps.webhooks import urls
from apps.webhooks.docs import UpdateDocumentWebhookRequest

DOC_ID = "68f6eab2-15c9-4ba5-967d-b76d92d10761"


def upsert_event(
    collection: dict | None = None, text: str | None = "# Терміни\n\n14 днів."
) -> UpdateDocumentWebhookRequest:
    return UpdateDocumentWebhookRequest.model_validate(
        {
            "id": "event-1",
            "event": "rag.upsert",
            "payload": {
                "id": DOC_ID,
                "model": {
                    "id": DOC_ID,
                    "url": "https://wiki/doc/terms",
                    "title": "Терміни доставки",
                    "text": text,
                    "language": "uk",
                    "collection": collection,
                    "breadcrumbs": ["Доставка"],
                },
            },
        }
    )


def remove_event() -> UpdateDocumentWebhookRequest:
    return UpdateDocumentWebhookRequest.model_validate(
        {
            "id": "event-2",
            "event": "rag.remove",
            "payload": {"id": DOC_ID, "model": None, "reason": "unflagged"},
        }
    )


def body(response) -> dict:
    """Route result as a dict: plain dicts pass through, JSONResponse errors are decoded."""
    if isinstance(response, dict):
        return response
    return {"status_code": response.status_code, **json.loads(response.body)}


class Store:
    """In-memory stand-in for the knowledge base SQL services, `ingest_document` and
    `delete_document_record` (indexing is exercised in test_ingest.py)."""

    def __init__(self, knowledge_bases, documents=()):
        self.knowledge_bases = {knowledge_base.name: knowledge_base for knowledge_base in knowledge_bases}
        self.documents = list(documents)
        self.ingests, self.deletes = [], []
        self.unchanged_for = set()

    def install(self, monkeypatch):
        monkeypatch.setattr(urls, "get_knowledge_base_by_name", lambda name: self.knowledge_bases.get(name))
        monkeypatch.setattr(
            urls,
            "list_knowledge_bases",
            lambda external_id=None: [k for k in self.knowledge_bases.values() if k.external_id == external_id],
        )
        monkeypatch.setattr(urls, "get_documents_by_external_id", self.find)
        monkeypatch.setattr(urls, "ingest_document", self.ingest)
        monkeypatch.setattr(urls, "delete_document_record", self.delete)
        return self

    def find(self, external_id, knowledge_base_ids=None):
        return [
            d
            for d in self.documents
            if d.external_id == external_id
            and (knowledge_base_ids is None or d.knowledge_base_id in knowledge_base_ids)
        ]

    def ingest(self, knowledge_base_id, external_id, text, metadata=None, doc_id=None):
        self.ingests.append(
            {"knowledge_base_id": knowledge_base_id, "external_id": external_id, "text": text, "metadata": metadata}
        )
        return IngestResult(f"doc-{knowledge_base_id}", "done", 1, unchanged=knowledge_base_id in self.unchanged_for)

    def delete(self, doc_id):
        self.deletes.append(doc_id)
        return True


def kb(name, knowledge_base_id, external_id=None):
    return SimpleNamespace(name=name, knowledge_base_id=knowledge_base_id, external_id=external_id)


def doc(doc_id, knowledge_base_id):
    return SimpleNamespace(doc_id=doc_id, knowledge_base_id=knowledge_base_id, external_id=DOC_ID)


# --- /knowledge_base/{name}/webhook_update ---------------------------------------------


def test_knowledge_base_route_upserts_into_named_knowledge_base_regardless_of_collection(monkeypatch):
    store = Store([kb("bot", "t-bot", external_id="chatbot"), kb("other", "t-other", external_id="col-1")])
    store.install(monkeypatch)

    result = body(urls.knowledge_base_webhook_update_route("bot", upsert_event({"id": "col-1", "name": "Доставка"})))

    assert result == {"status": "Ok.", "knowledge_base_count": 1}
    assert [call["knowledge_base_id"] for call in store.ingests] == ["t-bot"]
    call = store.ingests[0]
    assert call["external_id"] == DOC_ID
    assert call["text"].startswith("# Терміни")
    assert call["metadata"]["collection"] == "Доставка"
    assert call["metadata"]["title"] == "Терміни доставки"
    assert call["metadata"]["source"] == "https://wiki/doc/terms"
    assert call["metadata"]["breadcrumbs"] == ["Доставка"]


@pytest.mark.parametrize("collection", [{"id": "col-a", "name": "A"}, {"id": "col-b", "name": "B"}, None])
def test_knowledge_base_route_accepts_any_collection_or_none(monkeypatch, collection):
    store = Store([kb("bot", "t-bot")]).install(monkeypatch)

    result = body(urls.knowledge_base_webhook_update_route("bot", upsert_event(collection)))

    assert result["knowledge_base_count"] == 1
    assert store.ingests[0]["knowledge_base_id"] == "t-bot"


def test_repeated_event_is_a_noop_and_not_counted(monkeypatch):
    store = Store([kb("bot", "t-bot")]).install(monkeypatch)
    store.unchanged_for.add("t-bot")

    result = body(urls.knowledge_base_webhook_update_route("bot", upsert_event()))

    assert result == {"status": "Ok.", "knowledge_base_count": 0}


def test_ingest_failure_propagates_as_500(monkeypatch):
    store = Store([kb("bot", "t-bot")]).install(monkeypatch)

    def fail(**kwargs):
        raise RuntimeError("embedding model unavailable")

    monkeypatch.setattr(urls, "ingest_document", fail)

    result = body(urls.knowledge_base_webhook_update_route("bot", upsert_event()))

    assert result["status_code"] == 500
    assert store.deletes == []


def test_knowledge_base_route_unknown_knowledge_base_is_404(monkeypatch):
    Store([kb("bot", "t-bot")]).install(monkeypatch)

    result = body(urls.knowledge_base_webhook_update_route("missing", upsert_event()))

    assert result["status_code"] == 404


@pytest.mark.parametrize("text", [None, "", "   ", "\n\t "])
def test_knowledge_base_route_requires_text(monkeypatch, text):
    store = Store([kb("bot", "t-bot")]).install(monkeypatch)

    result = body(urls.knowledge_base_webhook_update_route("bot", upsert_event(text=text)))

    assert result["status_code"] == 422
    assert store.ingests == []


def test_knowledge_base_route_removes_only_from_named_knowledge_base(monkeypatch):
    store = Store(
        [kb("bot", "t-bot"), kb("other", "t-other")],
        [doc("d-bot", "t-bot"), doc("d-other", "t-other")],
    ).install(monkeypatch)

    result = body(urls.knowledge_base_webhook_update_route("bot", remove_event()))

    assert result == {"status": "Ok.", "knowledge_base_count": 1}
    assert store.deletes == ["d-bot"]


def test_knowledge_base_route_remove_of_unknown_document_is_not_an_error(monkeypatch):
    store = Store([kb("bot", "t-bot")]).install(monkeypatch)

    result = body(urls.knowledge_base_webhook_update_route("bot", remove_event()))

    assert result == {"status": "Nothing to remove.", "knowledge_base_count": 0}
    assert store.deletes == []


# --- /knowledge_base/webhook_update (collection routing, unchanged) ------------------------------


def test_collection_route_upserts_into_every_bound_knowledge_base(monkeypatch):
    store = Store(
        [
            kb("a", "t-a", external_id="col-1"),
            kb("b", "t-b", external_id="col-1"),
            kb("c", "t-c", external_id="col-2"),
        ]
    ).install(monkeypatch)

    result = body(urls.webhook_update_route(upsert_event({"id": "col-1", "name": "Доставка"})))

    assert result == {"status": "Ok.", "knowledge_base_count": 2}
    assert sorted(call["knowledge_base_id"] for call in store.ingests) == ["t-a", "t-b"]


def test_collection_route_unbound_collection_is_404(monkeypatch):
    Store([kb("a", "t-a", external_id="col-1")]).install(monkeypatch)

    result = body(urls.webhook_update_route(upsert_event({"id": "col-9", "name": "X"})))

    assert result["status_code"] == 404


@pytest.mark.parametrize("text", [None, "", "   ", "\n\t "])
def test_collection_route_requires_non_blank_text(monkeypatch, text):
    store = Store([kb("a", "t-a", external_id="col-1")]).install(monkeypatch)

    result = body(urls.webhook_update_route(upsert_event({"id": "col-1", "name": "X"}, text=text)))

    assert result["status_code"] == 422
    assert store.ingests == []


def test_collection_route_requires_collection(monkeypatch):
    Store([kb("a", "t-a", external_id="col-1")]).install(monkeypatch)

    result = body(urls.webhook_update_route(upsert_event(None)))

    assert result["status_code"] == 422


def test_collection_route_removes_from_all_knowledge_bases_and_404s_when_unknown(monkeypatch):
    store = Store([kb("a", "t-a"), kb("b", "t-b")], [doc("d-a", "t-a"), doc("d-b", "t-b")])
    store.install(monkeypatch)

    assert body(urls.webhook_update_route(remove_event())) == {"status": "Ok.", "knowledge_base_count": 2}
    assert sorted(store.deletes) == ["d-a", "d-b"]

    Store([kb("a", "t-a")]).install(monkeypatch)
    assert body(urls.webhook_update_route(remove_event()))["status_code"] == 404


# --- rejection logging (Kibana alerting) -----------------------------------------------


def test_knowledge_base_route_unknown_knowledge_base_logs_rejection(monkeypatch):
    Store([kb("bot", "t-bot")]).install(monkeypatch)
    logged = []
    monkeypatch.setattr(urls.log, "warning", logged.append)

    urls.knowledge_base_webhook_update_route("missing", upsert_event())

    assert logged == [
        'RAG_WEBHOOK_REJECTED knowledge_base=missing event=rag.upsert status=404 reason="Knowledge base not found."'
    ]


def test_collection_route_remove_of_unknown_document_is_not_logged_as_rejected(monkeypatch):
    Store([kb("a", "t-a")]).install(monkeypatch)
    logged = []
    monkeypatch.setattr(urls.log, "warning", logged.append)

    urls.webhook_update_route(remove_event())

    assert logged == []

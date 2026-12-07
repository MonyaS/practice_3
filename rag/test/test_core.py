from __future__ import annotations

from apps.documents.docs import CreateDocumentItem, UpdateDocumentRequest
from apps.documents.validation import validate_content
from apps.search.formatting import format_internal


def test_validate_content_rejects_blank_text():
    assert validate_content(CreateDocumentItem(content="   \n")) is not None
    assert validate_content(UpdateDocumentRequest(content="\t")) is not None


def test_validate_content_accepts_text():
    assert validate_content(CreateDocumentItem(content="x")) is None
    assert validate_content(CreateDocumentItem(content="x", external_id="a-1")) is None
    assert validate_content(UpdateDocumentRequest(content="x")) is None


def test_format_internal_concatenates_in_order():
    out = format_internal([("first", 0.9), ("second", 0.5)])
    assert out == {"result": "first\n---\nsecond"}


def test_format_internal_empty():
    assert format_internal([]) == {"result": ""}


def test_format_external_is_gone():
    import apps.search.formatting as formatting

    assert not hasattr(formatting, "format_external")


def test_routes_use_knowledge_base_prefix_and_no_tasks_routes():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from apps.documents.urls import documents_router
    from apps.knowledge_base.urls import knowledge_base_router
    from apps.search.urls import search_router
    from apps.webhooks import webhook_router

    app = FastAPI()
    for router in (knowledge_base_router, documents_router, search_router, webhook_router):
        app.include_router(router)

    paths = set(app.openapi()["paths"])
    assert paths == {
        "/knowledge_base",
        "/knowledge_base/{name}",
        "/knowledge_base/{name}/documents",
        "/knowledge_base/{name}/documents/{doc_id}",
        "/knowledge_base/{name}/search",
        "/knowledge_base/webhook_update",
        "/knowledge_base/{name}/webhook_update",
    }
    client = TestClient(app)
    assert client.get("/tasks").status_code == 404
    assert client.post("/tasks/bot/webhook_update", json={}).status_code == 404


def test_app_exposes_ping_health_and_no_settings():
    from fastapi.testclient import TestClient

    from app import app

    paths = set(app.openapi()["paths"])
    assert {"/ping", "/health"} <= paths
    assert "/settings" not in paths
    assert TestClient(app).get("/ping").json() == {"status": "ok"}


def test_token_required_guards_routes(monkeypatch):
    from fastapi.testclient import TestClient

    from app import app

    monkeypatch.setenv("AUTHORIZATION_TOKEN", "secret")
    client = TestClient(app)
    assert client.get("/knowledge_base").status_code == 401
    assert client.get("/knowledge_base", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_health_reports_db_state(monkeypatch):
    from unittest.mock import MagicMock

    from fastapi.testclient import TestClient

    from app import app
    from apps.common import health

    monkeypatch.setenv("HEALTH_TOKEN", "h")
    client = TestClient(app)
    assert client.get("/health").status_code == 401
    assert client.get("/health?token=bad").status_code == 401

    monkeypatch.setattr(health, "engine", MagicMock())
    assert client.get("/health?token=h").json() == {"db": "pass"}

    failing = MagicMock()
    failing.connect.side_effect = RuntimeError("down")
    monkeypatch.setattr(health, "engine", failing)
    assert client.get("/health?token=h").json() == {"db": "fail"}

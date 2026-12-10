"""Gaps left by the HW4 review: usage passthrough when finish() crashes, 422 on run endpoints, admin form errors."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
from helpers import answer, make_assistant, make_thread, scripted
from test_admin_chat import BASIC_AUTH, start_chat

import config
from apps.ai_agent.ai_agent_class import LLMAgent
from apps.general import budget

PRICED = {"fake-model": {"input": 1_000_000.0, "output": 0.0}}  # 1 USD per input token


def test_budget_charged_exactly_once_when_finish_crashes(
    client, auth, agent_env, monkeypatch, redis
):
    """The model answered (10 tokens = 10 USD), then finish() raised: usage is passed through and debited once."""
    monkeypatch.setattr(config, "MODEL_PRICES", PRICED)
    agent_env.model = scripted(answer("hi", tokens=10))

    async def boom(self: LLMAgent, result: object) -> None:
        raise RuntimeError("db exploded in finish")

    monkeypatch.setattr(LLMAgent, "finish", boom)
    assistant_id = make_assistant(client, auth)
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"daily_budget_usd": 100}
    )
    thread_id = make_thread(client, auth)

    with TestClient(client.app, raise_server_exceptions=False) as crashing:
        response = crashing.post(
            f"/threads/{thread_id}/runs",
            headers=auth,
            json={"assistant_id": assistant_id},
        )
    assert response.status_code == 500

    assistant = SimpleNamespace(assistant_id=assistant_id, daily_budget_usd=100.0)
    ratio = asyncio.run(budget.used_ratio(redis, assistant, datetime.now(UTC)))
    assert ratio == pytest.approx(0.1)  # 10 / 100: once, not 0.2 and not 0


@pytest.mark.parametrize(
    "path,payload,field",
    [
        ("/threads/runs", {}, "assistant_id"),
        ("/threads/runs", {"assistant_id": "a", "temperature": 3}, "temperature"),
        ("/threads/runs", {"assistant_id": "a", "top_p": -0.1}, "top_p"),
        ("/threads/runs/stream", {}, "assistant_id"),
        ("/jobs", {}, "assistant_id"),
    ],
)
def test_run_endpoints_reject_invalid_body_with_422(client, auth, path, payload, field):
    response = client.post(path, headers=auth, json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "Validation error" and field in body["details"]


def test_run_in_thread_rejects_invalid_enum_and_json(client, auth):
    url = "/threads/thr_x/runs"
    bad_enum = client.post(
        url, headers=auth, json={"assistant_id": "a", "reasoning_effort": "extreme"}
    )
    assert bad_enum.status_code == 422
    assert "reasoning_effort" in bad_enum.json()["details"]
    bad_json = client.post(
        url, headers={**auth, "Content-Type": "application/json"}, content="{nope"
    )
    assert bad_json.status_code == 422
    assert bad_json.json()["details"] == {"_body": ["Invalid JSON"]}


def test_admin_chat_form_errors_redirect_with_message(client, auth, agent_env):
    agent_env.model = scripted(answer("never used"))
    assistant_id = make_assistant(client, auth)
    thread_id = start_chat(client, assistant_id)

    empty = client.post(
        f"/admin/chat/{thread_id}/send", data={"content": "  "}, headers=BASIC_AUTH
    )
    assert empty.status_code == 302
    assert "error=" in empty.headers["location"]
    assert "обов'язковим" in unquote(empty.headers["location"])
    assert not agent_env.model.seen  # the model was never called

    not_a_chat = make_thread(client, auth)
    plain = client.post(
        f"/admin/chat/{not_a_chat}/send", data={"content": "hi"}, headers=BASIC_AUTH
    )
    assert "не тестовий чат" in unquote(plain.headers["location"])

    unknown = client.post(
        "/admin/chat", data={"assistant_id": "asst_nope"}, headers=BASIC_AUTH
    )
    assert unknown.status_code == 302
    assert "Асистента не знайдено" in unquote(unknown.headers["location"])


def test_admin_requires_basic_auth(client):
    assert client.post("/admin/chat", data={"assistant_id": "x"}).status_code == 401

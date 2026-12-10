from __future__ import annotations

import json

import pytest
from helpers import answer, broken, make_assistant, make_thread, scripted

import config


@pytest.fixture(autouse=True)
def no_delay(monkeypatch):
    monkeypatch.setattr(config, "STREAM_CHUNK_DELAY_S", 0)


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def body(assistant_id):
    return {
        "assistant_id": assistant_id,
        "thread": {"messages": [{"role": "user", "content": "hi"}]},
    }


def test_events_and_order(client, auth, agent_env):
    agent_env.model = scripted(answer("один два  три\nчотири"))
    assistant_id = make_assistant(client, auth)
    response = client.post(
        "/threads/runs/stream", headers=auth, json=body(assistant_id)
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    names = [n for n, _ in events]
    assert names[0] == "run_started" and names[-1] == "run_completed"
    assert set(names[1:-1]) == {"delta"} and len(names) > 3
    assert (
        "".join(d["text"] for n, d in events if n == "delta") == "один два  три\nчотири"
    )
    completed = events[-1][1]
    assert completed["run"]["status"] == "completed"
    assert (
        completed["trace_id"]
        == response.headers["x-trace-id"]
        == events[0][1]["trace_id"]
    )
    assert events[0][1]["run_id"] == completed["run"]["id"]


def test_stream_in_existing_thread(client, auth, agent_env):
    agent_env.model = scripted(answer("ok"))
    assistant_id = make_assistant(client, auth)
    thread_id = make_thread(client, auth)
    response = client.post(
        f"/threads/{thread_id}/runs/stream",
        headers=auth,
        json={"assistant_id": assistant_id},
    )
    assert [n for n, _ in parse_sse(response.text)] == [
        "run_started",
        "delta",
        "run_completed",
    ]


def test_model_failure_is_an_error_event(client, auth, agent_env):
    agent_env.model = broken()
    assistant_id = make_assistant(client, auth)
    events = parse_sse(
        client.post("/threads/runs/stream", headers=auth, json=body(assistant_id)).text
    )
    assert [n for n, _ in events] == ["run_started", "error"]
    assert events[-1][1]["error"]


def test_429_is_plain_json_before_the_stream(client, auth, agent_env):
    agent_env.model = scripted(answer("a"), answer("b"))
    assistant_id = make_assistant(client, auth)
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"rate_limit_per_min": 1}
    )
    assert (
        client.post(
            "/threads/runs/stream", headers=auth, json=body(assistant_id)
        ).status_code
        == 200
    )
    blocked = client.post("/threads/runs/stream", headers=auth, json=body(assistant_id))
    assert blocked.status_code == 429
    assert blocked.headers["content-type"].startswith("application/json")
    assert (
        blocked.json() == {"error": "rate_limit_exceeded"}
        and "retry-after" in blocked.headers
    )


def test_unknown_assistant_is_404_and_auth_required(client, auth):
    assert (
        client.post(
            "/threads/runs/stream", headers=auth, json=body("asst_nope")
        ).status_code
        == 404
    )
    assert client.post("/threads/runs/stream", json=body("x")).status_code == 401

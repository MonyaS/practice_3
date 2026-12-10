from __future__ import annotations

from helpers import answer, make_assistant, make_thread, scripted

from app import app


def flat_routes() -> list[tuple[str, set[str]]]:
    """(path, methods) in matching order; include_router keeps whole routers as nested entries."""
    flat: list[tuple[str, set[str]]] = []
    for entry in app.routes:
        for route in (
            getattr(entry, "original_router", entry).routes
            if hasattr(entry, "original_router")
            else [entry]
        ):
            flat.append((route.path, route.methods))
    return flat


def index_of(method: str, path: str) -> int:
    return next(
        i
        for i, (p, methods) in enumerate(flat_routes())
        if p == path and method in methods
    )


def test_static_segments_are_registered_first():
    assert index_of("POST", "/threads/runs") < index_of("POST", "/threads/{thread_id}")
    assert index_of("POST", "/threads/runs/stream") < index_of(
        "POST", "/threads/{thread_id}"
    )
    assert index_of("POST", "/threads/{thread_id}/runs/stream") < index_of(
        "POST", "/threads/{thread_id}/runs/{run_id}"
    )


def test_threads_runs_is_not_read_as_a_thread_id(client, auth, agent_env):
    agent_env.model = scripted(answer("ok"))
    assistant_id = make_assistant(client, auth)
    response = client.post(
        "/threads/runs",
        headers=auth,
        json={
            "assistant_id": assistant_id,
            "thread": {"messages": [{"role": "user", "content": "hi"}]},
        },
    )
    assert response.status_code == 200 and response.json()["object"] == "thread.run"


def test_runs_stream_is_not_read_as_a_run_id(client, auth, agent_env):
    agent_env.model = scripted(answer("ok"))
    assistant_id = make_assistant(client, auth)
    thread_id = make_thread(client, auth)
    response = client.post(
        f"/threads/{thread_id}/runs/stream",
        headers=auth,
        json={"assistant_id": assistant_id},
    )
    assert response.headers["content-type"].startswith("text/event-stream")

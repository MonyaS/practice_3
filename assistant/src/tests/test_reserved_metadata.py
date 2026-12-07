from __future__ import annotations

from helpers import (
    Counter,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    side_effect_tool,
    thread_rows,
    tool_call,
)

from apps.general.validation import merge_metadata


def test_merge_metadata_drops_client_reserved_keys_and_keeps_stored_ones():
    merged = merge_metadata(
        {"a": 1, "type": "tool_call"}, {"type": "summary", "x": 2}, ("type",)
    )
    assert merged == {"a": 1, "type": "summary"}
    assert merge_metadata(None, None, ("type",)) == {}


def test_user_id_must_be_a_short_string(client, auth):
    def create(user_id):
        return client.post(
            "/threads",
            headers=auth,
            json={"messages": [], "metadata": {"user_id": user_id}},
        )

    assert create("u" * 100).status_code == 200
    assert create("u" * 101).status_code == 422
    assert create(12345).status_code == 422
    assert create(["a"]).status_code == 422
    thread_id = create("ok").get_json()["id"]
    modify = client.post(
        f"/threads/{thread_id}", headers=auth, json={"metadata": {"user_id": "x" * 101}}
    )
    assert modify.status_code == 422


def test_client_cannot_inject_message_type(client, auth):
    thread_id = make_thread(client, auth)
    created = client.post(
        f"/threads/{thread_id}/messages",
        headers=auth,
        json={
            "role": "assistant",
            "content": "not json",
            "metadata": {"type": "tool_call"},
        },
    ).get_json()
    assert "type" not in created["metadata"]
    modified = client.post(
        f"/threads/{thread_id}/messages/{created['id']}",
        headers=auth,
        json={"metadata": {"type": "summary", "note": "x"}},
    ).get_json()
    assert modified["metadata"] == {"note": "x"}


def test_client_cannot_erase_required_action_or_set_it(client, auth, agent_env):
    counter = Counter()
    agent_env.tools = [side_effect_tool(counter)]
    agent_env.model = scripted(tool_call("send_money", {"to": "bob", "amount": 5}))
    assistant_id = make_assistant(client, auth, ["send_money"])
    thread_id = make_thread(client, auth, "send", {"user_id": "u1"})
    run = run_agent(
        client,
        auth,
        thread_id,
        assistant_id,
        metadata={"required_action": {"tool_call_id": "evil"}, "k": "v"},
    ).get_json()
    assert run["required_action"]["tool"] == "send_money"
    assert run["metadata"]["k"] == "v"

    modified = client.post(
        f"/threads/{thread_id}/runs/{run['id']}", headers=auth, json={"metadata": {}}
    ).get_json()
    assert modified["required_action"]["tool"] == "send_money"
    assert thread_rows(client, auth, thread_id)  # sanity: thread still readable
    assert counter.calls == 0

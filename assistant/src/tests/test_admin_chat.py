"""Admin test-chat: talk to a real assistant through the actual run pipeline from the browser."""

from __future__ import annotations

import base64

from tests.helpers import (
    Counter,
    answer,
    make_assistant,
    scripted,
    side_effect_tool,
    tool_call,
)

BASIC_AUTH = {
    "Authorization": "Basic " + base64.b64encode(b"admin:test-token").decode()
}


def start_chat(client, assistant_id: str) -> str:
    response = client.post(
        "/admin/chat", data={"assistant_id": assistant_id}, headers=BASIC_AUTH
    )
    assert response.status_code == 302, response.text
    return response.headers["location"].rsplit("/", 1)[-1]


def test_send_message_persists_reply_and_renders_it(client, auth, agent_env):
    assistant_id = make_assistant(client, auth)
    thread_id = start_chat(client, assistant_id)

    agent_env.model = scripted(answer("Hello back!"))
    send = client.post(
        f"/admin/chat/{thread_id}/send",
        data={"content": "hi there"},
        headers=BASIC_AUTH,
    )
    assert send.status_code == 302, send.text

    page = client.get(f"/admin/chat/{thread_id}", headers=BASIC_AUTH)
    text = page.text
    assert "hi there" in text
    assert "Hello back!" in text
    assert "Очікує підтвердження" not in text


def test_confirm_flow_runs_the_pending_tool_once(client, auth, agent_env):
    assistant_id = make_assistant(client, auth, tools=["send_money"])
    thread_id = start_chat(client, assistant_id)

    counter = Counter()
    agent_env.tools = [side_effect_tool(counter, name="send_money")]
    agent_env.model = scripted(tool_call("send_money", {"to": "bob", "amount": 5}))
    client.post(
        f"/admin/chat/{thread_id}/send",
        data={"content": "send 5 to bob"},
        headers=BASIC_AUTH,
    )

    waiting = client.get(f"/admin/chat/{thread_id}", headers=BASIC_AUTH).text
    assert "Очікує підтвердження" in waiting
    assert "send_money" in waiting
    assert counter.calls == 0

    run_id = waiting.split('name="run_id" value="')[1].split('"')[0]
    agent_env.model = scripted(answer("Done, sent 5 to bob."))
    confirm = client.post(
        f"/admin/chat/{thread_id}/confirm",
        data={"run_id": run_id, "approve": "true"},
        headers=BASIC_AUTH,
    )
    assert confirm.status_code == 302, confirm.text
    assert counter.calls == 1

    done = client.get(f"/admin/chat/{thread_id}", headers=BASIC_AUTH).text
    assert "Done, sent 5 to bob." in done
    assert "Очікує підтвердження" not in done


def test_chat_index_lists_started_threads(client, auth, agent_env):
    assistant_id = make_assistant(client, auth)
    thread_id = start_chat(client, assistant_id)
    index = client.get("/admin/chat", headers=BASIC_AUTH).text
    assert thread_id in index


def test_admin_chat_is_charged_and_blocked_by_budget(
    client, auth, agent_env, monkeypatch
):
    import config

    monkeypatch.setattr(
        config, "MODEL_PRICES", {"fake-model": {"input": 1_000_000.0, "output": 0.0}}
    )
    assistant_id = make_assistant(client, auth)
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"daily_budget_usd": 5}
    )
    thread_id = start_chat(client, assistant_id)
    agent_env.model = scripted(answer("one", tokens=10), answer("two", tokens=10))
    for _ in range(2):
        client.post(
            f"/admin/chat/{thread_id}/send", data={"content": "hi"}, headers=BASIC_AUTH
        )
    page = client.get(f"/admin/chat/{thread_id}", headers=BASIC_AUTH).text
    assert "one" in page
    assert "two" not in page  # the second send was stopped by the daily budget guard


def test_confirm_blocked_by_budget_leaves_run_requires_action(
    client, auth, agent_env, monkeypatch
):
    import config

    monkeypatch.setattr(
        config, "MODEL_PRICES", {"fake-model": {"input": 1_000_000.0, "output": 0.0}}
    )
    assistant_id = make_assistant(client, auth, tools=["send_money"])
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"daily_budget_usd": 5}
    )
    thread_id = start_chat(client, assistant_id)
    counter = Counter()
    agent_env.tools = [side_effect_tool(counter, name="send_money")]
    agent_env.model = scripted(tool_call("send_money", {"to": "bob", "amount": 5}))
    client.post(
        f"/admin/chat/{thread_id}/send", data={"content": "go"}, headers=BASIC_AUTH
    )  # this call spends the whole budget and parks the run on requires_action
    waiting = client.get(f"/admin/chat/{thread_id}", headers=BASIC_AUTH).text
    run_id = waiting.split('name="run_id" value="')[1].split('"')[0]

    confirm = {"run_id": run_id, "approve": "true"}
    blocked = client.post(
        f"/admin/chat/{thread_id}/confirm", data=confirm, headers=BASIC_AUTH
    )
    assert blocked.status_code == 302
    assert counter.calls == 0
    after = client.get(f"/admin/chat/{thread_id}", headers=BASIC_AUTH).text
    assert (
        "Очікує підтвердження" in after
    )  # still requires_action, not stuck in_progress
    assert "вже підтверджується" not in after

    # Budget lifted: the very same run can still be confirmed and executes the tool once.
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"daily_budget_usd": 1e12}
    )
    agent_env.model = scripted(answer("sent"))
    client.post(f"/admin/chat/{thread_id}/confirm", data=confirm, headers=BASIC_AUTH)
    assert counter.calls == 1

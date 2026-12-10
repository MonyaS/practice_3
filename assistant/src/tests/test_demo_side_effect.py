from __future__ import annotations

import pytest
from helpers import (
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    thread_rows,
    tool_call,
)

from apps.ai_agent.tools import demo_side_effect


class CountingOrder(dict):
    """Order dict that counts status writes, so a double-processed cancel is visible."""

    writes = 0

    def __setitem__(self, key, value):
        if key == "status":
            type(self).writes += 1
        super().__setitem__(key, value)


@pytest.fixture
def orders(monkeypatch):
    CountingOrder.writes = 0
    fixture = {
        "DEMO-001": CountingOrder(status="pending", item="Notebook"),
        "DEMO-002": CountingOrder(status="pending", item="Headphones"),
    }
    monkeypatch.setattr(demo_side_effect, "ORDERS", fixture)
    return fixture


def setup_paused(client, auth, agent_env, order_id="DEMO-001"):
    # the real local tool is attached by name; agent_env only stubs the MCP side
    agent_env.model = scripted(
        tool_call("cancel_demo_order", {"order_id": order_id}), answer("Cancelled.")
    )
    assistant_id = make_assistant(client, auth, ["cancel_demo_order"])
    thread_id = make_thread(client, auth, "cancel my order", {"user_id": "u1"})
    return thread_id, run_agent(client, auth, thread_id, assistant_id)


def confirm(client, auth, thread_id, run_id, approve):
    return client.post(
        f"/threads/{thread_id}/runs/{run_id}/confirm",
        headers=auth,
        json={"approve": approve},
    )


def test_valid_order_is_gated_and_not_cancelled_before_confirmation(
    client, auth, agent_env, orders
):
    _thread_id, response = setup_paused(client, auth, agent_env)
    run = response.json()
    assert run["status"] == "requires_action"
    assert run["required_action"]["tool"] == "cancel_demo_order"
    assert orders["DEMO-001"]["status"] == "pending" and CountingOrder.writes == 0


def test_approve_cancels_the_order_once(client, auth, agent_env, orders):
    thread_id, response = setup_paused(client, auth, agent_env)
    agent_env.model = scripted(answer("Cancelled."))
    run = confirm(client, auth, thread_id, response.json()["id"], True).json()
    assert run["status"] == "completed"
    assert orders["DEMO-001"]["status"] == "cancelled" and CountingOrder.writes == 1


def test_repeated_confirm_does_not_process_the_order_twice(
    client, auth, agent_env, orders
):
    thread_id, response = setup_paused(client, auth, agent_env)
    run_id = response.json()["id"]
    agent_env.model = scripted(answer("Cancelled."))
    confirm(client, auth, thread_id, run_id, True)
    assert confirm(client, auth, thread_id, run_id, True).status_code == 409

    # same action, same idempotency key, new run: answered from the side-effect log
    agent_env.model = scripted(
        tool_call("cancel_demo_order", {"order_id": "DEMO-001"}, "call_2"),
        answer("Already done."),
    )
    assistant_id = make_assistant(client, auth, ["cancel_demo_order"], "second")
    run = run_agent(client, auth, thread_id, assistant_id).json()
    assert run["status"] == "completed"
    assert orders["DEMO-001"]["status"] == "cancelled" and CountingOrder.writes == 1
    tool_texts = [
        r["content"]
        for r in thread_rows(client, auth, thread_id)
        if r["role"] == "tool"
    ]
    assert any("already performed earlier" in t for t in tool_texts)


def test_decline_leaves_the_order_untouched(client, auth, agent_env, orders):
    thread_id, response = setup_paused(client, auth, agent_env)
    agent_env.model = scripted(answer("Okay."))
    run = confirm(client, auth, thread_id, response.json()["id"], False).json()
    assert run["status"] == "completed"
    assert orders["DEMO-001"]["status"] == "pending" and CountingOrder.writes == 0


def test_unknown_order_id_returns_not_found_without_exception(orders):
    assert "not found" in demo_side_effect.cancel_demo_order("NOPE")
    assert CountingOrder.writes == 0

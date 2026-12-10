from __future__ import annotations

import asyncio

from helpers import (
    Counter,
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    side_effect_tool,
    thread_rows,
    tool_call,
)

ARGS = {"to": "bob", "amount": 5}


def setup_paused(client, auth, agent_env, counter, thread_user="u1"):
    agent_env.tools = [side_effect_tool(counter)]
    agent_env.model = scripted(
        tool_call("send_money", ARGS), answer("Done, sent 5 to bob.")
    )
    assistant_id = make_assistant(client, auth, ["send_money"])
    thread_id = make_thread(client, auth, "send bob 5", {"user_id": thread_user})
    response = run_agent(client, auth, thread_id, assistant_id)
    return thread_id, response


def confirm(client, auth, thread_id, run_id, approve):
    return client.post(
        f"/threads/{thread_id}/runs/{run_id}/confirm",
        headers=auth,
        json={"approve": approve},
    )


def test_without_confirmation_run_requires_action_and_tool_is_not_called(
    client, auth, agent_env
):
    counter = Counter()
    _thread_id, response = setup_paused(client, auth, agent_env, counter)
    run = response.json()
    assert response.status_code == 200 and run["status"] == "requires_action"
    assert (
        run["required_action"]["tool"] == "send_money"
        and run["required_action"]["args"] == ARGS
    )
    assert counter.calls == 0


def test_approve_false_never_calls_the_tool(client, auth, agent_env):
    counter = Counter()
    thread_id, response = setup_paused(client, auth, agent_env, counter)
    agent_env.model = scripted(answer("Okay, cancelled."))
    run = confirm(client, auth, thread_id, response.json()["id"], False).json()
    assert (
        run["status"] == "completed"
        and counter.calls == 0
        and run["required_action"] is None
    )
    assert "declined" in " ".join(
        r["content"]
        for r in thread_rows(client, auth, thread_id)
        if r["role"] == "tool"
    )


def test_approve_true_calls_the_tool_once_and_answer_is_saved(client, auth, agent_env):
    counter = Counter()
    thread_id, response = setup_paused(client, auth, agent_env, counter)
    run_id = response.json()["id"]
    agent_env.model = scripted(answer("Done, sent 5 to bob."))
    run = confirm(client, auth, thread_id, run_id, True).json()
    assert run["status"] == "completed" and counter.calls == 1
    assert thread_rows(client, auth, thread_id)[-1]["content"] == "Done, sent 5 to bob."


def test_repeated_confirm_after_completion_is_409_and_tool_stays_at_one_call(
    client, auth, agent_env
):
    counter = Counter()
    thread_id, response = setup_paused(client, auth, agent_env, counter)
    run_id = response.json()["id"]
    agent_env.model = scripted(answer("ok"))
    confirm(client, auth, thread_id, run_id, True)
    assert confirm(client, auth, thread_id, run_id, True).status_code == 409
    assert counter.calls == 1


def test_same_action_in_a_new_run_of_the_thread_is_deduplicated(
    client, auth, agent_env
):
    counter = Counter()
    thread_id, response = setup_paused(client, auth, agent_env, counter)
    agent_env.model = scripted(answer("sent"))
    confirm(client, auth, thread_id, response.json()["id"], True)

    # the model asks for exactly the same action again: side_effect_log answers, the tool is not re-run
    agent_env.model = scripted(
        tool_call("send_money", ARGS, "call_2"), answer("again?")
    )
    run = run_agent(
        client, auth, thread_id, make_assistant(client, auth, ["send_money"], "second")
    ).json()
    assert run["status"] == "completed" and counter.calls == 1


def test_missing_parameter_is_a_question_not_a_call(client, auth, agent_env):
    counter = Counter()
    agent_env.tools = [side_effect_tool(counter)]
    agent_env.model = scripted(
        tool_call("send_money", {"to": "bob"}), answer("How much should I send?")
    )
    assistant_id = make_assistant(client, auth, ["send_money"])
    thread_id = make_thread(client, auth, "send bob money", {"user_id": "u1"})
    run = run_agent(client, auth, thread_id, assistant_id).json()
    assert run["status"] == "completed" and counter.calls == 0
    assert (
        thread_rows(client, auth, thread_id)[-1]["content"] == "How much should I send?"
    )


def test_confirm_unknown_run_is_404_and_completed_run_is_409(client, auth, agent_env):
    assert confirm(client, auth, "thread_none", "run_none", True).status_code == 404
    agent_env.model = scripted(answer("hi"))
    thread_id = make_thread(client, auth)
    run = run_agent(client, auth, thread_id, make_assistant(client, auth)).json()
    assert confirm(client, auth, thread_id, run["id"], True).status_code == 409


def test_confirm_validates_body(client, auth):
    assert (
        client.post("/threads/t/runs/r/confirm", headers=auth, json={}).status_code
        == 422
    )


def test_two_concurrent_confirms_run_the_tool_only_once(
    client, auth, agent_env, monkeypatch
):
    from apps.runs.run_class import Run

    counter = Counter()
    thread_id, response = setup_paused(client, auth, agent_env, counter)
    run_id = response.json()["id"]
    # Both requests read the run while it is still "requires_action", before either of them writes.
    stale = [
        asyncio.run(Run.get_run_for_execution(thread_id, run_id)) for _ in range(2)
    ]
    assert all(r.status == "requires_action" for r in stale)

    async def next_stale(cls, thread_id, run_id):
        return stale.pop(0)

    monkeypatch.setattr(Run, "get_run_for_execution", classmethod(next_stale))
    agent_env.model = scripted(answer("Done, sent 5 to bob."))

    first = confirm(client, auth, thread_id, run_id, True)
    second = confirm(client, auth, thread_id, run_id, True)

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    assert counter.calls == 1


def test_claim_run_for_resume_succeeds_once(client, auth, agent_env):
    from apps.runs.sql_service import claim_run_for_resume

    thread_id, response = setup_paused(client, auth, agent_env, Counter())
    run_id = response.json()["id"]
    assert asyncio.run(claim_run_for_resume(thread_id, run_id)) is True
    assert asyncio.run(claim_run_for_resume(thread_id, run_id)) is False

from __future__ import annotations

from helpers import answer, broken, make_assistant, read_tool, scripted, tool_call

import config


def ask(client, auth, assistant_id, text="як справи?", **extra):
    body = {
        "assistant_id": assistant_id,
        "thread": {"messages": [{"role": "user", "content": text}], **extra},
    }
    return client.post("/threads/runs", headers=auth, json=body)


def test_identical_request_is_a_hit(client, auth, agent_env):
    agent_env.model = scripted(
        answer("перша відповідь")
    )  # a second model call would blow up
    assistant_id = make_assistant(client, auth)
    first = ask(client, auth, assistant_id)
    assert first.status_code == 200 and first.json()["status"] == "completed"
    second = ask(client, auth, assistant_id)
    assert second.status_code == 200
    assert second.json() == {"cached": True, "answer": "перша відповідь", "usage": {}}
    assert (
        "cached" not in ask(client, auth, assistant_id, text="інше питання").json()
    )  # another request: a miss


def test_user_id_is_never_cached(client, auth, agent_env):
    agent_env.model = scripted(answer("one"), answer("two"))
    assistant_id = make_assistant(client, auth)
    first = ask(client, auth, assistant_id, metadata={"user_id": "u1"})
    second = ask(client, auth, assistant_id, metadata={"user_id": "u1"})
    assert "cached" not in first.json() and "cached" not in second.json()


def test_uncacheable_tool_is_never_cached(client, auth, agent_env):
    agent_env.tools = [read_tool(name="get_user_balance")]
    agent_env.model = scripted(
        tool_call("get_user_balance", {"query": "x"}),
        answer("balance 1"),
        tool_call("get_user_balance", {"query": "x"}),
        answer("balance 2"),
    )
    assistant_id = make_assistant(client, auth)
    assert ask(client, auth, assistant_id).status_code == 200
    second = ask(client, auth, assistant_id)
    assert "cached" not in second.json()  # ran again, not served from cache


def test_allowed_tool_is_cached(client, auth, agent_env):
    agent_env.tools = [read_tool(name="search_in_knowledge_base")]
    agent_env.model = scripted(
        tool_call("search_in_knowledge_base", {"query": "x"}), answer("з бази")
    )
    assistant_id = make_assistant(client, auth)
    assert ask(client, auth, assistant_id).status_code == 200
    assert ask(client, auth, assistant_id).json()["cached"] is True


def test_failed_and_incomplete_runs_are_not_cached(
    client, auth, agent_env, monkeypatch
):
    agent_env.model = broken()  # the model call fails -> status fail
    assistant_id = make_assistant(client, auth)
    assert ask(client, auth, assistant_id).status_code == 500
    agent_env.model = scripted(answer("recovered"))
    recovered = ask(client, auth, assistant_id)  # not a cache hit of the error
    assert recovered.status_code == 200 and "cached" not in recovered.json()

    monkeypatch.setattr(config, "MAX_STEPS", 1)
    agent_env.tools = [read_tool(name="search_in_knowledge_base")]
    agent_env.model = scripted(
        tool_call("search_in_knowledge_base", {"query": "x"}),
        tool_call("search_in_knowledge_base", {"query": "y"}, "call_2"),
        answer("late"),
    )
    other = make_assistant(client, auth, name="limited")
    assert ask(client, auth, other).json()["status"] == "incomplete"
    agent_env.model = scripted(
        tool_call("search_in_knowledge_base", {"query": "x"}), answer("fine")
    )
    assert "cached" not in ask(client, auth, other).json()


def test_hit_costs_no_rate_limit_slot(client, auth, agent_env):
    agent_env.model = scripted(answer("a"), answer("b"))
    assistant_id = make_assistant(client, auth)
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"rate_limit_per_min": 1}
    )
    assert ask(client, auth, assistant_id).status_code == 200
    assert ask(client, auth, assistant_id).json()["cached"] is True  # no slot used
    assert ask(client, auth, assistant_id, text="інше").status_code == 429


def test_cache_key_changes_with_version(client, auth, agent_env, monkeypatch):
    agent_env.model = scripted(answer("v1"), answer("v2"))
    assistant_id = make_assistant(client, auth)
    ask(client, auth, assistant_id)
    monkeypatch.setattr(config, "CACHE_VERSION", "2")
    assert "cached" not in ask(client, auth, assistant_id).json()

from __future__ import annotations

import asyncio
import time

from helpers import (
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    thread_rows,
    tool_call,
)

import config
from apps.memory.fact_class import Fact
from apps.memory.sql_service import get_active_facts, upsert_fact


def test_expired_fact_is_not_in_the_prompt():
    now = int(time.time())
    asyncio.run(upsert_fact("u1", "old", "OLD FACT", "user", 30, now=now - 40 * 86400))
    asyncio.run(upsert_fact("u1", "new", "NEW FACT", "user", 30, now=now))
    block = asyncio.run(Fact.facts_block("u1"))
    assert "NEW FACT" in block and "OLD FACT" not in block


def test_same_key_replaces_and_restarts_ttl():
    now = int(time.time())
    asyncio.run(
        upsert_fact("u1", "city", "lives in Kyiv", "user", 30, now=now - 29 * 86400)
    )
    asyncio.run(upsert_fact("u1", "city", "lives in Lviv", "user", 30, now=now))
    facts = asyncio.run(get_active_facts("u1", 10, now=now + 5 * 86400))
    assert [f.fact for f in facts] == ["lives in Lviv"]


def test_limit_and_freshest_first(monkeypatch):
    now = int(time.time())
    for i in range(5):
        asyncio.run(
            upsert_fact("u1", f"k{i}", f"fact {i}", "user", 30, now=now - (5 - i) * 100)
        )
    monkeypatch.setattr(config, "FACTS_IN_PROMPT", 3)
    lines = asyncio.run(Fact.facts_block("u1")).splitlines()[1:]
    assert lines == ["- fact 4", "- fact 3", "- fact 2"]


def test_facts_are_per_user():
    asyncio.run(Fact.remember("u1", "k", "u1 fact"))
    assert asyncio.run(Fact.facts_block("u2")) == ""


def test_thread_gets_a_user_id_when_client_sends_none(client, auth):
    thread = client.post("/threads", headers=auth, json={"messages": []}).json()
    assert thread["metadata"]["user_id"]
    kept = client.post(
        "/threads", headers=auth, json={"messages": [], "metadata": {"user_id": "me"}}
    ).json()
    assert kept["metadata"]["user_id"] == "me"


def test_remember_fact_tool_stores_a_fact_for_the_threads_user(client, auth, agent_env):
    agent_env.model = scripted(
        tool_call(
            "remember_fact", {"key": "name", "fact": "The user's name is Olena."}
        ),
        answer("Nice to meet you!"),
    )
    thread_id = make_thread(client, auth, "I am Olena", {"user_id": "u1"})
    run = run_agent(client, auth, thread_id, make_assistant(client, auth)).json()
    assert run["status"] == "completed"
    assert "Olena" in asyncio.run(Fact.facts_block("u1"))


def test_summary_after_threshold_old_rows_stay(client, auth, agent_env, monkeypatch):
    monkeypatch.setattr(config, "SUMMARY_TRIGGER_TOKENS", 200)
    monkeypatch.setattr(config, "SUMMARY_KEEP_MESSAGES", 2)
    thread_id = client.post(
        "/threads",
        headers=auth,
        json={
            "messages": [
                {
                    "role": "user" if i % 2 == 0 else "assistant",
                    "content": f"message-{i} " + "x" * 400,
                }
                for i in range(10)
            ]
            + [{"role": "user", "content": "the newest question"}]
        },
    ).json()["id"]
    before = len(thread_rows(client, auth, thread_id))

    # 1st reply feeds the summarizer, 2nd is the agent's answer
    agent_env.model = scripted(
        answer("SUMMARY OF EARLIER TALK"), answer("final answer")
    )
    run = run_agent(client, auth, thread_id, make_assistant(client, auth)).json()
    assert run["status"] == "completed"

    rows = thread_rows(client, auth, thread_id)
    summaries = [r for r in rows if (r["metadata"] or {}).get("type") == "summary"]
    assert len(summaries) == 1 and summaries[0]["content"] == "SUMMARY OF EARLIER TALK"
    assert len(rows) == before + 2  # nothing deleted: + summary row + answer
    assert all(
        f"message-{i} " in " ".join(r["content"] for r in rows) for i in range(10)
    )

    sent = agent_env.model.seen[1]  # what the agent model really received
    flat = " ".join(m.content for m in sent)
    assert "SUMMARY OF EARLIER TALK" in flat and "the newest question" in flat
    assert "message-0 " not in flat and len(sent) <= 4  # system + summary + last 2

    # next run starts from summary + kept rows, not from the whole history
    monkeypatch.setattr(config, "SUMMARY_TRIGGER_TOKENS", 10**9)
    client.post(
        f"/threads/{thread_id}/messages",
        headers=auth,
        json={"role": "user", "content": "follow-up"},
    )
    agent_env.model = scripted(answer("second answer"))
    run_agent(client, auth, thread_id, make_assistant(client, auth, name="again"))
    again = " ".join(m.content for m in agent_env.model.seen[0])
    assert (
        "SUMMARY OF EARLIER TALK" in again
        and "message-0 " not in again
        and "follow-up" in again
    )


def test_short_history_is_not_summarized(client, auth, agent_env):
    agent_env.model = scripted(answer("hi"))
    thread_id = make_thread(client, auth, "short")
    run_agent(client, auth, thread_id, make_assistant(client, auth))
    assert not [
        r
        for r in thread_rows(client, auth, thread_id)
        if (r["metadata"] or {}).get("type") == "summary"
    ]


def test_too_long_fact_is_rejected_and_block_wording_is_not_blind_trust():
    import pytest

    from apps.memory.fact_class import MAX_FACT_CHARS

    with pytest.raises(ValueError):
        asyncio.run(Fact.remember("u1", "k", "x" * (MAX_FACT_CHARS + 1)))
    asyncio.run(Fact.remember("u1", "k", "x" * MAX_FACT_CHARS))
    block = asyncio.run(Fact.facts_block("u1"))
    assert (
        "trust them" not in block and "current message always takes priority" in block
    )

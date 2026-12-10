from __future__ import annotations

import asyncio

from helpers import (
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    thread_rows,
)

from apps.memory.fact_class import Fact
from apps.memory.sql_service import get_active_facts


def answered_thread(client, auth, agent_env, user_id="u1"):
    agent_env.model = scripted(answer("Delivery takes 7 days."))
    thread_id = make_thread(client, auth, "how long is delivery?", {"user_id": user_id})
    run_agent(client, auth, thread_id, make_assistant(client, auth))
    return thread_id, thread_rows(client, auth, thread_id)[-1]["id"]


def rate(client, auth, message_id, **body):
    return client.post(f"/messages/{message_id}/feedback", headers=auth, json=body)


def test_unknown_message_is_404(client, auth):
    assert rate(client, auth, "msg_nope", rating="good").status_code == 404


def test_invalid_rating_is_422(client, auth, agent_env):
    _, message_id = answered_thread(client, auth, agent_env)
    assert rate(client, auth, message_id, rating="meh").status_code == 422
    assert rate(client, auth, message_id).status_code == 422
    assert (
        rate(client, auth, message_id, rating="bad", correction="").status_code == 422
    )


def test_good_stores_no_fact(client, auth, agent_env):
    _, message_id = answered_thread(client, auth, agent_env)
    response = rate(client, auth, message_id, rating="good")
    assert response.status_code == 200 and response.json()["remembered"] is False
    assert asyncio.run(get_active_facts("u1", 10)) == []


def test_bad_without_correction_stores_no_fact(client, auth, agent_env):
    _, message_id = answered_thread(client, auth, agent_env)
    assert rate(client, auth, message_id, rating="bad").json()["remembered"] is False
    assert asyncio.run(get_active_facts("u1", 10)) == []


def test_bad_with_correction_becomes_a_feedback_fact_of_the_threads_user(
    client, auth, agent_env
):
    _, message_id = answered_thread(client, auth, agent_env)
    assert (
        rate(
            client, auth, message_id, rating="bad", correction="Delivery takes 3 days."
        ).status_code
        == 200
    )
    (fact,) = asyncio.run(get_active_facts("u1", 10))
    assert (
        fact.key == f"feedback:{message_id}"
        and fact.source == "feedback"
        and fact.fact == "Delivery takes 3 days."
    )
    assert asyncio.run(Fact.facts_block("u2")) == ""


def test_rating_again_replaces_the_fact(client, auth, agent_env):
    _, message_id = answered_thread(client, auth, agent_env)
    rate(client, auth, message_id, rating="bad", correction="first")
    rate(client, auth, message_id, rating="bad", correction="second")
    assert [f.fact for f in asyncio.run(get_active_facts("u1", 10))] == ["second"]


def test_next_request_of_the_same_user_sees_the_correction(client, auth, agent_env):
    _, message_id = answered_thread(client, auth, agent_env)
    first_system = agent_env.model.seen[0][0].content
    assert "3 days" not in first_system

    rate(client, auth, message_id, rating="bad", correction="Delivery takes 3 days.")

    agent_env.model = scripted(answer("Delivery takes 3 days."))
    same_user = make_thread(client, auth, "how long is delivery?", {"user_id": "u1"})
    run_agent(client, auth, same_user, make_assistant(client, auth, name="b"))
    assert "Delivery takes 3 days." in agent_env.model.seen[0][0].content

    agent_env.model = scripted(answer("Delivery takes 7 days."))
    other_user = make_thread(client, auth, "how long is delivery?", {"user_id": "u2"})
    run_agent(client, auth, other_user, make_assistant(client, auth, name="c"))
    assert "3 days" not in agent_env.model.seen[0][0].content


def test_long_correction_is_truncated_into_the_fact(client, auth, agent_env):
    from apps.memory.fact_class import MAX_FACT_CHARS

    _, message_id = answered_thread(client, auth, agent_env)
    response = rate(client, auth, message_id, rating="bad", correction="y" * 2000)
    assert response.status_code == 200 and response.json()["remembered"] is True
    (fact,) = asyncio.run(get_active_facts("u1", 10))
    assert len(fact.fact) == MAX_FACT_CHARS

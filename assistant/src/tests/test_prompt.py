from __future__ import annotations

from helpers import (
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    thread_rows,
)


def test_system_message_is_assistant_prompt_plus_additional(client, auth, agent_env):
    agent_env.model = scripted(answer("hi"))
    assistant_id = make_assistant(client, auth)
    thread_id = make_thread(client, auth)
    run_agent(
        client,
        auth,
        thread_id,
        assistant_id,
        additional_instructions="Be brief {not a variable}",
    )
    system = agent_env.model.seen[0][0].content
    assert (
        system.startswith("You are a test assistant. Today is ")
        and "{current_date}" not in system
    )
    assert system.endswith("Be brief {not a variable}")


def test_missing_prompt_variable_is_a_friendly_failed_run(client, auth, agent_env):
    agent_env.model = scripted(answer("never"))
    response = client.post(
        "/assistants",
        headers=auth,
        json={
            "provider": "openai",
            "model": "m",
            "prompts": [{"language": "en", "text": "Hello {customer_name}"}],
        },
    )
    thread_id = make_thread(client, auth)
    run = run_agent(client, auth, thread_id, response.json()["id"])
    assert run.status_code == 500
    body = run.json()
    assert body["status"] == "fail" and "customer_name" in body["last_error"]
    assert [r["role"] for r in thread_rows(client, auth, thread_id)] == ["user"]

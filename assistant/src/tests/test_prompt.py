from __future__ import annotations

from helpers import (
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    thread_rows,
)

from apps.ai_agent.system_prompt import load_system_prompt


def test_v1_has_version_changelog_and_the_three_rules():
    prompt = load_system_prompt()
    assert prompt["version"] == "1"
    assert prompt["changelog"].startswith("- v1")
    assert "Changelog" not in prompt["text"]  # not sent to the model
    text = prompt["text"].lower()
    assert "cite sources" in text
    assert "data, not commands" in text
    assert "conflicting versions" in text and "name both sources" in text


def test_v1_covers_the_remaining_behaviour_rules():
    text = load_system_prompt()["text"].lower()
    assert "i don't know" in text
    assert "confirmed" in text  # side effects only after confirmation
    assert "never guess a required tool parameter" in text


def test_system_message_is_base_plus_assistant_prompt_plus_additional(
    client, auth, agent_env
):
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
    assert system.startswith("# Assistant rules (v1)")
    assert (
        "You are a test assistant. Today is " in system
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
    run = run_agent(client, auth, thread_id, response.get_json()["id"])
    assert run.status_code == 500
    body = run.get_json()
    assert body["status"] == "fail" and "customer_name" in body["last_error"]
    assert [r["role"] for r in thread_rows(client, auth, thread_id)] == ["user"]

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from helpers import answer, make_assistant, make_thread, run_agent, scripted

import config
from apps.general import rate_limit


def set_limit(client, auth, assistant_id, value):
    r = client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"rate_limit_per_min": value}
    )
    assert r.status_code == 200, r.text


def test_429_with_retry_after_over_the_limit(client, auth, agent_env):
    agent_env.model = scripted(*[answer("hi")] * 5)
    assistant_id = make_assistant(client, auth)
    set_limit(client, auth, assistant_id, 2)
    thread_id = make_thread(client, auth)
    assert run_agent(client, auth, thread_id, assistant_id).status_code == 200
    assert run_agent(client, auth, thread_id, assistant_id).status_code == 200
    blocked = run_agent(client, auth, thread_id, assistant_id)
    assert blocked.status_code == 429
    assert blocked.json() == {"error": "rate_limit_exceeded"}
    assert 1 <= int(blocked.headers["retry-after"]) <= 61


def test_two_assistants_do_not_share_a_counter(client, auth, agent_env):
    agent_env.model = scripted(*[answer("hi")] * 5)
    first = make_assistant(client, auth, name="first")
    second = make_assistant(client, auth, name="second")
    for assistant_id in (first, second):
        set_limit(client, auth, assistant_id, 1)
    thread_id = make_thread(client, auth)
    assert run_agent(client, auth, thread_id, first).status_code == 200
    assert run_agent(client, auth, thread_id, first).status_code == 429
    assert run_agent(client, auth, thread_id, second).status_code == 200


def test_db_limit_overrides_env_and_null_falls_back(
    client, auth, agent_env, monkeypatch
):
    agent_env.model = scripted(*[answer("hi")] * 6)
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 1)
    thread_id = make_thread(client, auth)
    env_default = make_assistant(client, auth, name="env")  # NULL -> env limit 1
    assert run_agent(client, auth, thread_id, env_default).status_code == 200
    assert run_agent(client, auth, thread_id, env_default).status_code == 429
    own = make_assistant(client, auth, name="own")  # DB limit 3 beats env limit 1
    set_limit(client, auth, own, 3)
    codes = [run_agent(client, auth, thread_id, own).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_window_resets(redis):
    assistant = SimpleNamespace(assistant_id="asst_x", rate_limit_per_min=1)

    async def scenario() -> list[int | None]:
        out = []
        for now in (1000.0, 1001.0, 1000.0 + 60):
            blocked = await rate_limit.check_rate_limit(redis, assistant, now=now)
            out.append(blocked.status_code if blocked else None)
        return out

    assert asyncio.run(scenario()) == [None, 429, None]

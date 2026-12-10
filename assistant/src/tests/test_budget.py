from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from helpers import answer, make_assistant, make_thread, run_agent, scripted

import config
from apps.general import budget

PRICED = {"fake-model": {"input": 1_000_000.0, "output": 0.0}}  # 1 USD per input token


def set_budget(client, auth, assistant_id, value):
    r = client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"daily_budget_usd": value}
    )
    assert r.status_code == 200, r.text


def test_budget_exhausted_is_429_daily_budget_exceeded(
    client, auth, agent_env, monkeypatch
):
    monkeypatch.setattr(config, "MODEL_PRICES", PRICED)
    agent_env.model = scripted(*[answer("hi", tokens=10)] * 3)  # one run costs 10 USD
    assistant_id = make_assistant(client, auth)
    set_budget(client, auth, assistant_id, 5)
    thread_id = make_thread(client, auth)
    assert run_agent(client, auth, thread_id, assistant_id).status_code == 200
    blocked = run_agent(client, auth, thread_id, assistant_id)
    assert blocked.status_code == 429
    assert blocked.json() == {"error": "daily_budget_exceeded"}
    assert blocked.json()["error"] != "rate_limit_exceeded"
    assert int(blocked.headers["retry-after"]) >= 1


def test_budget_is_per_assistant(client, auth, agent_env, monkeypatch):
    monkeypatch.setattr(config, "MODEL_PRICES", PRICED)
    agent_env.model = scripted(*[answer("hi", tokens=10)] * 4)
    spent = make_assistant(client, auth, name="spent")
    other = make_assistant(client, auth, name="other")
    set_budget(client, auth, spent, 5)
    set_budget(client, auth, other, 50)
    thread_id = make_thread(client, auth)
    assert run_agent(client, auth, thread_id, spent).status_code == 200
    assert run_agent(client, auth, thread_id, spent).status_code == 429
    assert run_agent(client, auth, thread_id, other).status_code == 200


def test_unknown_price_falls_back_to_tokens(client, auth, agent_env, monkeypatch):
    monkeypatch.setattr(config, "DAILY_BUDGET_TOKENS", 15)
    agent_env.model = scripted(
        *[answer("hi", tokens=10)] * 4
    )  # fake-model has no price
    assistant_id = make_assistant(client, auth)
    thread_id = make_thread(client, auth)
    codes = [
        run_agent(client, auth, thread_id, assistant_id).status_code for _ in range(3)
    ]
    assert codes == [200, 200, 429]


def test_null_budget_uses_env_default_and_zero_means_unlimited(
    client, auth, agent_env, monkeypatch
):
    monkeypatch.setattr(config, "MODEL_PRICES", PRICED)
    monkeypatch.setattr(config, "DAILY_BUDGET_USD", 5.0)
    agent_env.model = scripted(*[answer("hi", tokens=10)] * 4)
    thread_id = make_thread(client, auth)
    env_default = make_assistant(client, auth, name="env")
    assert run_agent(client, auth, thread_id, env_default).status_code == 200
    assert run_agent(client, auth, thread_id, env_default).status_code == 429
    unlimited = make_assistant(client, auth, name="unlimited")
    set_budget(client, auth, unlimited, 0)
    assert run_agent(client, auth, thread_id, unlimited).status_code == 200
    assert run_agent(client, auth, thread_id, unlimited).status_code == 200


def test_used_ratio_and_day_rollover(redis):
    assistant = SimpleNamespace(assistant_id="asst_x", daily_budget_usd=10.0)
    today = datetime(2026, 1, 1, 12, tzinfo=UTC)
    tomorrow = datetime(2026, 1, 2, 0, 1, tzinfo=UTC)

    async def scenario() -> tuple[float | None, float | None]:
        await budget.record_usage(redis, assistant, {"cost_usd": 8.0}, now=today)
        return (
            await budget.used_ratio(redis, assistant, now=today),
            await budget.used_ratio(redis, assistant, now=tomorrow),
        )

    assert asyncio.run(scenario()) == (0.8, 0.0)
    assert budget.seconds_to_midnight(today) == 12 * 3600 + 1

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from types import SimpleNamespace

from helpers import answer, make_assistant, make_thread, run_agent, scripted
from prometheus_client import REGISTRY

import config
from apps.ai_agent.trace import read_trace
from apps.general import budget
from apps.general.metrics import check_budget_alert, observe_answer, observe_budget
from apps.general.request_trace import REQUEST_EVENT_TYPES


def test_alert_below_and_above_the_threshold():
    assert check_budget_alert(0.79, "asst_1") is None
    assert check_budget_alert(None) is None
    message = check_budget_alert(0.8, "asst_1")
    assert message and "asst_1" in message and "80%" in message
    assert check_budget_alert(1.2, "asst_1")


def test_alert_threshold_is_configurable(monkeypatch):
    monkeypatch.setattr(config, "ALERT_BUDGET_RATIO", 0.5)
    assert check_budget_alert(0.5)


def test_observe_budget_sets_gauge_and_logs_only_at_threshold(caplog):
    with caplog.at_level(logging.WARNING):
        observe_budget("asst_low", 0.3)
        assert not [
            r for r in caplog.records if getattr(r, "event", "") == "budget_alert"
        ]
        observe_budget("asst_high", 0.85)
    alerts = [r for r in caplog.records if getattr(r, "event", "") == "budget_alert"]
    assert len(alerts) == 1 and alerts[0].assistant_id == "asst_high"
    assert (
        REGISTRY.get_sample_value("budget_used_ratio", {"assistant_id": "asst_high"})
        == 0.85
    )


def test_alert_fires_from_a_real_run(client, auth, agent_env, monkeypatch, caplog):
    monkeypatch.setattr(
        config, "MODEL_PRICES", {"fake-model": {"input": 1_000_000.0, "output": 0.0}}
    )
    agent_env.model = scripted(answer("hi", tokens=9))  # 9 USD of a 10 USD budget = 90%
    assistant_id = make_assistant(client, auth)
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"daily_budget_usd": 10}
    )
    with caplog.at_level(logging.WARNING):
        assert (
            run_agent(client, auth, make_thread(client, auth), assistant_id).status_code
            == 200
        )
    assert any(getattr(r, "event", "") == "budget_alert" for r in caplog.records)


def test_metrics_endpoint_exposes_the_signals(client, auth, agent_env):
    agent_env.model = scripted(answer("не знаю, вибачте"), answer("ok"))
    assistant_id = make_assistant(client, auth)
    client.post(
        f"/assistants/{assistant_id}", headers=auth, json={"rate_limit_per_min": 1}
    )
    thread_id = make_thread(client, auth)
    run_agent(client, auth, thread_id, assistant_id)
    assert run_agent(client, auth, thread_id, assistant_id).status_code == 429
    text = client.get("/metrics").text
    for name in (
        "http_request_duration_seconds_bucket",
        'http_requests_total{method="POST",route="/threads/{thread_id}/runs",status="429"}',
        'limit_blocks_total{reason="rate_limit"}',
        "guardrail_blocks_total",
        "dont_know_answers_total",
        "budget_used_ratio",
        "jobs_in_flight",
    ):
        assert name in text or name.split("{")[0] in text, name


def test_dont_know_share_counts_only_admissions():
    before = REGISTRY.get_sample_value("dont_know_answers_total") or 0
    answers_before = REGISTRY.get_sample_value("answers_total") or 0
    observe_answer("Вибачте, я не знаю.")
    observe_answer("Доставка триває 3 дні.")
    assert REGISTRY.get_sample_value("dont_know_answers_total") == before + 1
    assert REGISTRY.get_sample_value("answers_total") == answers_before + 2


def test_trace_id_links_to_the_run_and_holds_no_raw_text(client, auth, agent_env):
    import os

    agent_env.model = scripted(answer("secret-answer-text"))
    assistant_id = make_assistant(client, auth)
    response = client.post(
        "/threads/runs",
        headers=auth,
        json={
            "assistant_id": assistant_id,
            "thread": {
                "messages": [
                    {"role": "user", "content": "secret-question-text +380501234567"}
                ]
            },
        },
    )
    trace_id = response.headers["x-trace-id"]
    path = os.path.join(config.TRACE_DIR, "requests", f"{trace_id}.jsonl")
    events = read_trace(path)
    types = [e["type"] for e in events]
    assert set(types) <= set(REQUEST_EVENT_TYPES)
    assert types[0] == "request_received" and "run_linked" in types
    linked = next(e for e in events if e["type"] == "run_linked")
    assert linked["run_id"] == response.json()["id"]
    assert os.path.exists(os.path.join(config.TRACE_DIR, f"{linked['run_id']}.jsonl"))
    raw = open(path, encoding="utf-8").read()  # noqa: SIM115
    assert "secret-question-text" not in raw and "380501234567" not in raw
    guard_event = next(e for e in events if e["type"] == "guardrails")
    assert guard_event["pii_in_input"] == 1


def test_budget_ratio_matches_what_the_alert_reads(redis):
    assistant = SimpleNamespace(assistant_id="asst_z", daily_budget_usd=10.0)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    ratio = asyncio.run(
        budget.record_usage(redis, assistant, {"cost_usd": 8.0}, now=now)
    )
    assert ratio == 0.8 and check_budget_alert(ratio, "asst_z")

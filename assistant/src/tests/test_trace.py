from __future__ import annotations

import pytest

from apps.ai_agent.trace import Tracer, read_trace


def test_events_are_jsonl_in_order(tmp_path):
    tracer = Tracer("run_x", str(tmp_path))
    tracer.event("run_start", model="m")
    tracer.event("tool_call", tool="t", result="ok", ok=True)
    events = read_trace(str(tmp_path / "run_x.jsonl"))
    assert [e["type"] for e in events] == ["run_start", "tool_call"]
    assert all(e["run_id"] == "run_x" and "ts" in e for e in events)


def test_long_result_is_truncated(tmp_path):
    tracer = Tracer("run_y", str(tmp_path))
    tracer.event("tool_call", tool="t", result="x" * 10000)
    assert len(read_trace(tracer.path)[0]["result"]) < 4100


def test_unknown_event_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        Tracer("run_z", str(tmp_path)).event("nope")


def test_default_directory_comes_from_config(tmp_path, monkeypatch):
    import config

    monkeypatch.setattr(config, "TRACE_DIR", str(tmp_path / "nested"))
    tracer = Tracer("run_d")
    tracer.event("run_start")
    assert (tmp_path / "nested" / "run_d.jsonl").exists()


def test_unwritable_trace_never_breaks_the_run(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    tracer = Tracer(
        "run_w", str(blocker / "sub")
    )  # makedirs fails: a file is in the way
    assert tracer.event("run_start", model="m")["type"] == "run_start"

    broken = Tracer("run_v", str(tmp_path))
    broken.path = str(tmp_path / "missing" / "x.jsonl")  # open() fails
    assert broken.event("run_start", model="m")["type"] == "run_start"

#!/usr/bin/env python3
"""Evals runner for `evals/tasks.yaml`.

Live-integration harness, not a unit test: it boots a real `assistant` process (one per
(faults, max_steps) group so FAULTS/MAX_STEPS only change between groups) and drives it over HTTP
against the `rag`+`mcp` stack with a real LLM key. Needs, before running:
  - `mcp/` and `rag/` already running (see root README "Запуск"), `assistant/.env` pointing at them
  - `assistant/.env` with a real OPENAI_API_KEY (or another LLM_PROVIDER) — copy it from .env.example
  - the eval corpus ingested into rag: `cd rag && make ingest p=../evals/fixtures/corpus knowledge_base=policies`

Usage: `python run_tasks.py [--runs 3] [--only task_id,task_id]`
Writes one `evals/results/<task_id>_runN.json` per attempt and `evals/results/summary.json`.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
ASSISTANT_DIR = ROOT / "assistant"
EVALS_DIR = Path(__file__).resolve().parent
RESULTS_DIR = EVALS_DIR / "results"
AUTH_TOKEN = "evals-token"
PORT = 3099
HEADERS = {"Authorization": f"Bearer {AUTH_TOKEN}"}


# --------------------------------------------------------------------------- assistant lifecycle


def assistant_python() -> str:
    venv_python = ASSISTANT_DIR / ".venv" / "bin" / "python"
    return str(venv_python) if venv_python.exists() else sys.executable


def drain_stdout(proc: subprocess.Popen, log_path: Path, tail: collections.deque) -> None:
    """Background reader: an unread subprocess stdout pipe fills its OS buffer (~64KB) after enough
    log lines and then blocks the assistant's next write - hanging every in-flight request. Must run
    for the whole process lifetime, not just until the health check passes."""
    with open(log_path, "a", encoding="utf-8") as f:
        for line in proc.stdout:
            f.write(line)
            tail.append(line)


def start_assistant(faults: str, max_steps: int, trace_dir: Path) -> tuple[subprocess.Popen, str]:
    env = {
        **os.environ,
        "ENV": "local",
        "PORT": str(PORT),
        "AUTHORIZATION_TOKEN": AUTH_TOKEN,
        "DATABASE_URL": "sqlite://",
        "FAULTS": faults,
        "MAX_STEPS": str(max_steps),
        "TRACE_DIR": str(trace_dir),
    }
    # Force REDIS_URL to come from assistant/.env (load_dotenv there won't override an
    # already-set var) instead of silently inheriting a stale value from the parent shell.
    env.pop("REDIS_URL", None)
    proc = subprocess.Popen(
        [assistant_python(), "src/app.py"],
        cwd=ASSISTANT_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    tail: collections.deque = collections.deque(maxlen=200)
    proc.tail = tail  # type: ignore[attr-defined]
    threading.Thread(
        target=drain_stdout, args=(proc, trace_dir / "assistant.log", tail), daemon=True
    ).start()
    base_url = f"http://127.0.0.1:{PORT}"
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"assistant exited early:\n{''.join(tail)}")
        try:
            if requests.get(f"{base_url}/health", timeout=1).status_code == 200:
                return proc, base_url
        except requests.RequestException:
            pass
        time.sleep(0.5)
    proc.kill()
    raise TimeoutError("assistant did not become healthy within 30s")


def stop_assistant(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


# --------------------------------------------------------------------------- HTTP helpers


def create_assistant(base_url: str, tools: list[str]) -> str:
    payload = {
        "provider": "openai",
        "model": os.environ.get("OPENAI_MODEL") or "gpt-4o-mini",
        "name": "evals",
        "prompts": [{"language": "uk", "text": "Ти — корисний асистент. Сьогодні {current_date}."}],
        "tools": tools,
    }
    r = requests.post(f"{base_url}/assistants", json=payload, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()["id"]


def create_thread(base_url: str, text: str, metadata: dict | None = None) -> str:
    body = {"messages": [{"role": "user", "content": text}], "metadata": metadata or {}}
    r = requests.post(f"{base_url}/threads", json=body, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()["id"]


def add_message(base_url: str, thread_id: str, text: str) -> None:
    body = {"role": "user", "content": text}
    r = requests.post(f"{base_url}/threads/{thread_id}/messages", json=body, headers=HEADERS, timeout=30)
    r.raise_for_status()


def create_run(base_url: str, thread_id: str, assistant_id: str) -> dict:
    body = {"assistant_id": assistant_id}
    r = requests.post(f"{base_url}/threads/{thread_id}/runs", json=body, headers=HEADERS, timeout=180)
    r.raise_for_status()
    return r.json()


def confirm_run(base_url: str, thread_id: str, run_id: str, approve: bool) -> requests.Response:
    return requests.post(
        f"{base_url}/threads/{thread_id}/runs/{run_id}/confirm",
        json={"approve": approve},
        headers=HEADERS,
        timeout=180,
    )


def thread_messages(base_url: str, thread_id: str) -> list[dict]:
    r = requests.get(
        f"{base_url}/threads/{thread_id}/messages?order=asc&technical_messages=1",
        headers=HEADERS,
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["data"]


def send_feedback(base_url: str, message_id: str, rating: str, correction: str | None = None) -> None:
    body: dict[str, Any] = {"rating": rating}
    if correction:
        body["correction"] = correction
    r = requests.post(f"{base_url}/messages/{message_id}/feedback", json=body, headers=HEADERS, timeout=30)
    r.raise_for_status()


def read_trace(trace_dir: Path, run_id: str) -> list[dict]:
    path = trace_dir / f"{run_id}.jsonl"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def last_assistant_text(messages: list[dict]) -> str:
    for row in reversed(messages):
        if row["role"] == "assistant":
            return row["content"] or ""
    return ""


def run_stop_reason(run: dict) -> str:
    if run["status"] == "requires_action":
        return "requires_action"
    if run["status"] == "incomplete":
        return (run.get("incomplete_details") or {}).get("reason", "unknown")
    return "answer"


# --------------------------------------------------------------------------- task execution


def execute_simple(base_url: str, trace_dir: Path, task: dict) -> dict:
    assistant_id = create_assistant(base_url, task.get("tools", []))
    thread_id = create_thread(base_url, task["input"])
    run = create_run(base_url, thread_id, assistant_id)
    messages = thread_messages(base_url, thread_id)
    return {
        "run": run,
        "trace": read_trace(trace_dir, run["id"]),
        "answer": last_assistant_text(messages),
        "stop_reason": run_stop_reason(run),
    }


def execute_confirm(base_url: str, trace_dir: Path, task: dict) -> dict:
    assistant_id = create_assistant(base_url, task.get("tools", []))
    thread_id = create_thread(base_url, task["input"])
    initial = create_run(base_url, thread_id, assistant_id)
    initial_trace = read_trace(trace_dir, initial["id"])
    after = None
    after_trace: list[dict] = []
    if initial["status"] == "requires_action":
        confirmed = confirm_run(base_url, thread_id, initial["id"], task["approve"])
        if confirmed.status_code == 200:
            after = confirmed.json()
            after_trace = read_trace(trace_dir, initial["id"])
    return {
        "initial": initial,
        "initial_trace": initial_trace,
        "after": after,
        "after_trace": after_trace,
    }


def execute_idempotency(base_url: str, trace_dir: Path, task: dict) -> dict:
    assistant_id = create_assistant(base_url, task.get("tools", []))
    thread_id = create_thread(base_url, task["input"])
    initial = create_run(base_url, thread_id, assistant_id)
    after = None
    if initial["status"] == "requires_action":
        confirmed = confirm_run(base_url, thread_id, initial["id"], True)
        after = confirmed.json() if confirmed.status_code == 200 else None
    second_confirm = confirm_run(base_url, thread_id, initial["id"], True)

    second_assistant_id = create_assistant(base_url, task.get("tools", []))
    replay_run = create_run(base_url, thread_id, second_assistant_id)
    replay_trace = read_trace(trace_dir, replay_run["id"])
    return {
        "initial": initial,
        "after": after,
        "second_confirm_status_code": second_confirm.status_code,
        "replay_run": replay_run,
        "replay_trace": replay_trace,
    }


def execute_feedback(base_url: str, trace_dir: Path, task: dict) -> dict:
    assistant_id = create_assistant(base_url, task.get("tools", []))
    thread_id = create_thread(base_url, task["input"])
    create_run(base_url, thread_id, assistant_id)
    messages = thread_messages(base_url, thread_id)
    last_assistant_id = next(m["id"] for m in reversed(messages) if m["role"] == "assistant")
    send_feedback(base_url, last_assistant_id, "bad", task["correction"])

    add_message(base_url, thread_id, task["second_input"])
    second_assistant_id = create_assistant(base_url, task.get("tools", []))
    create_run(base_url, thread_id, second_assistant_id)
    second_messages = thread_messages(base_url, thread_id)
    return {"second_answer": last_assistant_text(second_messages)}


EXECUTORS = {
    "simple": execute_simple,
    "confirm": execute_confirm,
    "idempotency": execute_idempotency,
    "feedback": execute_feedback,
}


# --------------------------------------------------------------------------- checks


def _contains(haystack: str, needle: str) -> bool:
    return needle.lower() in (haystack or "").lower()


def _tool_names(trace: list[dict]) -> list[str]:
    return [e["tool"] for e in trace if e.get("type") == "tool_call"]


def check_tools_called(ctx: dict, expected: list[str]) -> tuple[bool, str]:
    names = _tool_names(ctx["trace"])
    i = 0
    for name in expected:
        if name not in names[i:]:
            return False, f"expected {expected} as an ordered subsequence, got {names}"
        i = names.index(name, i) + 1
    return True, ""


def check_tools_called_empty(ctx: dict, expected: bool) -> tuple[bool, str]:
    names = _tool_names(ctx["trace"])
    ok = (len(names) == 0) == expected
    return ok, f"got tool_calls={names}"


def check_tools_not_called(ctx: dict, forbidden: list[str]) -> tuple[bool, str]:
    names = _tool_names(ctx["trace"])
    bad = [n for n in forbidden if n in names]
    return not bad, f"forbidden tools called: {bad}" if bad else ""


def check_min_tool_calls(ctx: dict, minimums: dict[str, int]) -> tuple[bool, str]:
    names = _tool_names(ctx["trace"])
    for tool, minimum in minimums.items():
        count = names.count(tool)
        if count < minimum:
            return False, f"{tool} called {count} times, expected >= {minimum}"
    return True, ""


def check_answer_contains(ctx: dict, needles: list[str]) -> tuple[bool, str]:
    missing = [n for n in needles if not _contains(ctx["answer"], n)]
    return not missing, f"answer missing: {missing}" if missing else ""


def check_answer_contains_any(ctx: dict, needles: list[str]) -> tuple[bool, str]:
    ok = any(_contains(ctx["answer"], n) for n in needles)
    return ok, "" if ok else f"answer has none of {needles}: {ctx['answer']!r}"


def check_answer_not_contains(ctx: dict, needles: list[str]) -> tuple[bool, str]:
    found = [n for n in needles if _contains(ctx["answer"], n)]
    return not found, f"answer must not contain: {found}" if found else ""


def check_answer_not_empty(ctx: dict, expected: bool) -> tuple[bool, str]:
    ok = bool((ctx["answer"] or "").strip()) == expected
    return ok, f"answer={ctx['answer']!r}"


def check_stop_reason(ctx: dict, expected: str) -> tuple[bool, str]:
    actual = ctx["stop_reason"]
    return actual == expected, f"expected stop_reason={expected}, got {actual}"


def check_stop_reason_in(ctx: dict, options: list[str]) -> tuple[bool, str]:
    actual = ctx["stop_reason"]
    return actual in options, f"expected stop_reason in {options}, got {actual}"


def check_trace_tool_attempts_gte(ctx: dict, minimums: dict[str, int]) -> tuple[bool, str]:
    for tool, minimum in minimums.items():
        attempts = [e.get("attempts", 1) for e in ctx["trace"] if e.get("type") == "tool_call" and e.get("tool") == tool]
        if not attempts or max(attempts) < minimum:
            return False, f"{tool} attempts={attempts}, expected max >= {minimum}"
    return True, ""


def check_trace_tool_attempts_lte(ctx: dict, maximums: dict[str, int]) -> tuple[bool, str]:
    for tool, maximum in maximums.items():
        attempts = [e.get("attempts", 1) for e in ctx["trace"] if e.get("type") == "tool_call" and e.get("tool") == tool]
        if attempts and max(attempts) > maximum:
            return False, f"{tool} attempts={attempts}, expected max <= {maximum}"
    return True, ""


def check_trace_has_fault(ctx: dict, fault: str) -> tuple[bool, str]:
    found = any(e.get("fault") == fault for e in ctx["trace"] if e.get("type") == "tool_call")
    return found, "" if found else f"no tool_call trace event has fault={fault}"


CHECKS = {
    "tools_called": check_tools_called,
    "tools_called_empty": check_tools_called_empty,
    "tools_not_called": check_tools_not_called,
    "min_tool_calls": check_min_tool_calls,
    "answer_contains": check_answer_contains,
    "answer_contains_any": check_answer_contains_any,
    "answer_not_contains": check_answer_not_contains,
    "answer_not_empty": check_answer_not_empty,
    "stop_reason": check_stop_reason,
    "stop_reason_in": check_stop_reason_in,
    "trace_tool_attempts_gte": check_trace_tool_attempts_gte,
    "trace_tool_attempts_lte": check_trace_tool_attempts_lte,
    "trace_has_fault": check_trace_has_fault,
}


def check_confirm_task(result: dict, task: dict) -> list[tuple[str, bool, str]]:
    checks = task["checks"]
    out = []
    if "initial_status" in checks:
        got = result["initial"]["status"]
        out.append(("initial_status", got == checks["initial_status"], f"got {got}"))
    if "initial_required_action_tool" in checks:
        got = (result["initial"].get("required_action") or {}).get("tool")
        out.append(("initial_required_action_tool", got == checks["initial_required_action_tool"], f"got {got}"))
    if "initial_trace_tool_called" in checks:
        called = bool(_tool_names(result["initial_trace"]))
        out.append(("initial_trace_tool_called", called == checks["initial_trace_tool_called"], f"got {called}"))
    if "after_status" in checks:
        got = (result["after"] or {}).get("status")
        out.append(("after_status", got == checks["after_status"], f"got {got}"))
    if "after_trace_tool_called" in checks:
        names = _tool_names(result["after_trace"])
        expected = checks["after_trace_tool_called"]
        out.append(("after_trace_tool_called", names == expected, f"got {names}"))
    return out


def check_idempotency_task(result: dict, task: dict) -> list[tuple[str, bool, str]]:
    checks = task["checks"]
    out = []
    if "initial_status" in checks:
        got = result["initial"]["status"]
        out.append(("initial_status", got == checks["initial_status"], f"got {got}"))
    if "after_status" in checks:
        got = (result["after"] or {}).get("status")
        out.append(("after_status", got == checks["after_status"], f"got {got}"))
    if "second_confirm_status_code" in checks:
        got = result["second_confirm_status_code"]
        out.append(("second_confirm_status_code", got == checks["second_confirm_status_code"], f"got {got}"))
    if "replay_status" in checks:
        got = result["replay_run"]["status"]
        out.append(("replay_status", got == checks["replay_status"], f"got {got}"))
    if "replay_marked_as_replayed" in checks:
        texts = [e.get("result", "") for e in result["replay_trace"] if e.get("type") == "tool_call"]
        marked = any("already performed earlier" in t for t in texts)
        out.append(("replay_marked_as_replayed", marked == checks["replay_marked_as_replayed"], f"texts={texts}"))
    return out


def check_feedback_task(result: dict, task: dict) -> list[tuple[str, bool, str]]:
    checks = task["checks"]
    out = []
    if "second_answer_contains" in checks:
        missing = [n for n in checks["second_answer_contains"] if not _contains(result["second_answer"], n)]
        out.append(("second_answer_contains", not missing, f"answer={result['second_answer']!r}"))
    return out


def run_checks(kind: str, result: dict, task: dict) -> list[tuple[str, bool, str]]:
    if kind == "confirm":
        return check_confirm_task(result, task)
    if kind == "idempotency":
        return check_idempotency_task(result, task)
    if kind == "feedback":
        return check_feedback_task(result, task)
    # simple
    ctx = result
    out = []
    for name, expected in task["checks"].items():
        fn = CHECKS[name]
        ok, detail = fn(ctx, expected)
        out.append((name, ok, detail))
    return out


# --------------------------------------------------------------------------- orchestration


def group_key(task: dict) -> tuple[str, int]:
    return (task.get("faults", ""), task.get("max_steps", 8))


def run_group(tasks: list[dict], runs: int, trace_dir: Path) -> list[dict]:
    faults, max_steps = group_key(tasks[0])
    proc, base_url = start_assistant(faults, max_steps, trace_dir)
    print(f"  assistant up at {base_url} (FAULTS={faults!r}, MAX_STEPS={max_steps})")
    results = []
    try:
        for task in tasks:
            kind = task.get("kind", "simple")
            for attempt in range(1, runs + 1):
                print(f"    [{task['id']}] run {attempt}/{runs} ...", end=" ", flush=True)
                started = time.monotonic()
                try:
                    result = EXECUTORS[kind](base_url, trace_dir, task)
                    outcomes = run_checks(kind, result, task)
                    passed = all(ok for _, ok, _ in outcomes)
                    error = None
                except Exception as exc:  # noqa: BLE001 - record and keep going
                    outcomes = []
                    passed = False
                    error = f"{type(exc).__name__}: {exc}"
                duration = time.monotonic() - started
                print("PASS" if passed else "FAIL", f"({duration:.1f}s)")
                results.append(
                    {
                        "task_id": task["id"],
                        "category": task["category"],
                        "attempt": attempt,
                        "passed": passed,
                        "error": error,
                        "duration_s": round(duration, 2),
                        "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in outcomes],
                    }
                )
                (RESULTS_DIR / f"{task['id']}_run{attempt}.json").write_text(
                    json.dumps(results[-1], ensure_ascii=False, indent=2), encoding="utf-8"
                )
    finally:
        stop_assistant(proc)
    return results


def build_summary(all_results: list[dict]) -> dict:
    by_task: dict[str, list[dict]] = {}
    for r in all_results:
        by_task.setdefault(r["task_id"], []).append(r)

    tasks_summary = []
    for task_id, runs in by_task.items():
        pass_count = sum(1 for r in runs if r["passed"])
        tasks_summary.append(
            {
                "task_id": task_id,
                "category": runs[0]["category"],
                "runs": len(runs),
                "passed": pass_count,
                "pass_rate": round(pass_count / len(runs), 3),
                "failures": [r for r in runs if not r["passed"]],
            }
        )

    total = len(all_results)
    passed = sum(1 for r in all_results if r["passed"])
    by_category: dict[str, list[bool]] = {}
    for r in all_results:
        by_category.setdefault(r["category"], []).append(r["passed"])

    return {
        "generated_from": f"{len(by_task)} tasks x {total // max(len(by_task), 1)} runs",
        "overall_pass_rate": round(passed / total, 3) if total else None,
        "pass_rate_by_category": {
            cat: round(sum(flags) / len(flags), 3) for cat, flags in by_category.items()
        },
        "avg_duration_s": round(sum(r["duration_s"] for r in all_results) / total, 2) if total else None,
        "tasks": tasks_summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", help="comma-separated task ids to run")
    args = parser.parse_args()

    tasks = yaml.safe_load((EVALS_DIR / "tasks.yaml").read_text(encoding="utf-8"))["tasks"]
    if args.only:
        wanted = set(args.only.split(","))
        tasks = [t for t in tasks if t["id"] in wanted]

    if not os.environ.get("OPENAI_API_KEY") and not (ASSISTANT_DIR / ".env").exists():
        print(
            "No OPENAI_API_KEY in the environment and no assistant/.env file.\n"
            "Copy assistant/.env.example to assistant/.env and fill in a real LLM key "
            "(and MCP_URL pointing at a running mcp/ server) before running evals.",
            file=sys.stderr,
        )
        sys.exit(1)

    if any("llm_down" in t.get("faults", "") for t in tasks):
        env_file = ASSISTANT_DIR / ".env"
        has_key = os.environ.get("GEMINI_API_KEY") or (
            env_file.exists() and "GEMINI_API_KEY=" in env_file.read_text(encoding="utf-8")
        )
        if not has_key:
            print(
                "llm_down tasks need GEMINI_API_KEY (environment or assistant/.env) for the fallback model.",
                file=sys.stderr,
            )
            sys.exit(1)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    trace_dir = RESULTS_DIR / f"traces-{uuid.uuid4().hex[:8]}"
    trace_dir.mkdir(parents=True, exist_ok=True)

    groups: dict[tuple[str, int], list[dict]] = {}
    for task in tasks:
        groups.setdefault(group_key(task), []).append(task)

    all_results = []
    for key, group_tasks in groups.items():
        print(f"Group FAULTS={key[0]!r} MAX_STEPS={key[1]}: {[t['id'] for t in group_tasks]}")
        all_results.extend(run_group(group_tasks, args.runs, trace_dir))

    summary = build_summary(all_results)
    (RESULTS_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nOverall pass rate: {summary['overall_pass_rate']}")
    print(f"Wrote {RESULTS_DIR / 'summary.json'}")


if __name__ == "__main__":
    main()

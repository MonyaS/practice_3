#!/usr/bin/env python3
"""HW4 step 2 benchmark: latency (TTFT / e2e / p50 / p99, per stage) and cost per 1000 requests.

Reuses `run_tasks.py` (assistant lifecycle, HTTP helpers, trace reader); measures time/money on clean
queries from `benchmark_queries.yaml`, not correctness (that stays in `run_tasks.py`).

  python benchmark.py run [--runs 3] [--warm-hits 3] [--rag-restarted]   # live: needs Redis, rag, mcp, LLM key
  python benchmark.py report --traces DIR [--records FILE] [--rag-log FILE] [--answers-only]   # offline
  python benchmark.py selfcheck                                          # synthetic-trace asserts

Run it with the assistant venv (`../assistant/.venv/bin/python`): it needs requests/yaml/dotenv.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import requests
import yaml

import run_tasks
from run_tasks import EVALS_DIR, HEADERS, RESULTS_DIR, ROOT

sys.path.insert(0, str(ROOT / "assistant" / "src"))
from config import DEFAULT_MODEL_PRICES  # noqa: E402

SEARCH_TOOL = "search_in_knowledge_base"
PER_MILLION = 1_000_000
Prices = dict[str, dict[str, float]]


# --------------------------------------------------------------------------- numbers


def pct(values: list[float], p: float) -> float:
    """Nearest-rank percentile (for N~60, p99 is effectively the max)."""
    if not values:
        return math.nan
    ordered = sorted(values)
    return ordered[max(math.ceil(p / 100 * len(ordered)) - 1, 0)]


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else math.nan


def num(value: float, digits: int = 2) -> str:
    return "-" if math.isnan(value) else f"{value:.{digits}f}"


def stat_row(label: str, values: list[float], digits: int = 2) -> str:
    cells = [num(pct(values, p), digits) for p in (50, 90, 99)] + [num(max(values, default=math.nan), digits)]
    return f"| {label} | {len(values)} | " + " | ".join(cells) + " |"


STAT_HEADER = "| Метрика | N | p50 | p90 | p99 | max |\n|---|---|---|---|---|---|"


def call_cost(model: str, input_tokens: int, output_tokens: int, cached: int, prices: Prices) -> tuple[float, float, float]:
    """(uncached input, cached input, output) USD; same formula as debug_middleware.calculate_cost."""
    price = prices.get(model) or next((p for name, p in prices.items() if model.startswith(name)), None)
    if not price:
        return 0.0, 0.0, 0.0
    return (
        (input_tokens - cached) * price.get("input", 0.0) / PER_MILLION,
        cached * price.get("cache", price.get("input", 0.0)) / PER_MILLION,
        output_tokens * price.get("output", 0.0) / PER_MILLION,
    )


# --------------------------------------------------------------------------- trace parsing


@dataclass
class RunStats:
    run_id: str
    stop_reason: str
    e2e_s: float
    model_ms: list[float]
    search_ms: list[float]  # ts-gap of search_in_knowledge_base tool calls
    tool_ms: list[float]  # ts-gap of every other tool call
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    cost_in: float
    cost_cached: float
    cost_out: float
    recorded_cost: float

    @property
    def cost(self) -> float:
        return self.cost_in + self.cost_cached + self.cost_out


def parse_run(events: list[dict], prices: Prices) -> RunStats | None:
    """Stages from one run trace. Tool time = ts(tool_call) - ts(previous model_call/tool_call): model_call is
    written right after the model answers, tool_call right after the tool returns, so the gap is the tool time
    (sequential tools in one step each get their own gap; the sum per step is the same either way)."""
    ends = [e for e in events if e["type"] == "run_end"]
    if not ends:
        return None
    stats = RunStats(events[0]["run_id"], ends[-1].get("stop_reason", ""), 0.0, [], [], [], 0, 0, 0, 0.0, 0.0, 0.0, 0.0)
    prev_ts = segment_start = events[0]["ts"]
    for e in events:
        kind = e["type"]
        if kind == "run_start":  # a resumed (confirmed) run starts a new segment
            prev_ts = segment_start = e["ts"]
        elif kind == "model_call":
            stats.model_ms.append(float(e["latency_ms"]))
            stats.input_tokens += e["input_tokens"]
            stats.output_tokens += e["output_tokens"]
            stats.cached_tokens += e["cached_tokens"]
            c_in, c_cached, c_out = call_cost(e["model"], e["input_tokens"], e["output_tokens"], e["cached_tokens"], prices)
            stats.cost_in += c_in
            stats.cost_cached += c_cached
            stats.cost_out += c_out
            prev_ts = e["ts"]
        elif kind == "tool_call":
            (stats.search_ms if e["tool"] == SEARCH_TOOL else stats.tool_ms).append((e["ts"] - prev_ts) * 1000)
            prev_ts = e["ts"]
        elif kind == "run_end":
            stats.e2e_s += e["ts"] - segment_start
            stats.recorded_cost += e.get("cost_usd", 0.0)
    return stats


def load_traces(trace_dir: Path, prices: Prices) -> list[RunStats]:
    runs = []
    for path in sorted(trace_dir.glob("*.jsonl")):
        with open(path, encoding="utf-8") as f:
            events = [json.loads(line) for line in f if line.strip()]
        stats = parse_run(events, prices) if events else None
        if stats:
            runs.append(stats)
    return runs


def rag_timings(text: str) -> tuple[list[float], list[float]]:
    """(vector search ms, rerank ms) from rag log lines; independent of the LOG_FORMAT prefix."""
    vector = [float(m) for m in re.findall(r"Vector search: \d+ candidates in (\d+) ms", text)]
    rerank = [float(m) for m in re.findall(r"Rerank: \d+ candidates in (\d+) ms", text)]
    return vector, rerank


# --------------------------------------------------------------------------- live records


@dataclass
class Record:
    query_id: str
    mode: str  # stream | cache_miss | cache_hit
    cold: bool
    ttft_s: float | None
    e2e_s: float | None
    cached: bool
    run_id: str | None
    trace_id: str | None
    error: str | None = None


def load_records(path: Path) -> tuple[dict, list[Record]]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["meta"], [Record(**r) for r in data["records"]]


# --------------------------------------------------------------------------- report


def trace_section(runs: list[RunStats]) -> list[str]:
    reasons: dict[str, int] = {}
    for r in runs:
        reasons[r.stop_reason] = reasons.get(r.stop_reason, 0) + 1
    return [
        f"Runs with run_end: {len(runs)}; stop_reason: {reasons}",
        "",
        STAT_HEADER,
        stat_row("e2e run, s (run_end - run_start)", [r.e2e_s for r in runs]),
        stat_row("model_call, ms (per call)", [m for r in runs for m in r.model_ms], 0),
        stat_row("model total per run, ms", [sum(r.model_ms) for r in runs], 0),
        stat_row("tool (not search), ms (ts-gap)", [m for r in runs for m in r.tool_ms], 0),
        stat_row("search_in_knowledge_base, ms (ts-gap)", [m for r in runs for m in r.search_ms], 0),
    ]


def rag_section(runs: list[RunStats], rag_text: str) -> list[str]:
    vector, rerank = rag_timings(rag_text)
    lines = ["", STAT_HEADER, stat_row("vector search, ms (rag log)", vector, 0), stat_row("rerank, ms (rag log)", rerank, 0)]
    search = [m for r in runs for m in r.search_ms]
    if search and vector and rerank:
        overhead = pct(search, 50) - pct(vector, 50) - pct(rerank, 50)
        lines.append(f"\nMCP/HTTP overhead p50 = search gap p50 - vector p50 - rerank p50 = {overhead:.0f} ms")
    return lines


def cost_section(runs: list[RunStats]) -> list[str]:
    n = len(runs)
    if not n:
        return []
    totals = {
        "input (uncached)": sum(r.cost_in for r in runs),
        "input (cached)": sum(r.cost_cached for r in runs),
        "output": sum(r.cost_out for r in runs),
    }
    lines = [
        "",
        f"Tokens per run (mean): in {mean([r.input_tokens for r in runs]):.0f} "
        f"(cached {mean([r.cached_tokens for r in runs]):.0f}), out {mean([r.output_tokens for r in runs]):.0f}",
        f"Recorded cost_usd sum in run_end: {sum(r.recorded_cost for r in runs):.6f} (0 => recomputed below)",
        "",
        "| Стаття | USD / запит | USD / 1000 |",
        "|---|---|---|",
    ]
    for label, total in totals.items():
        lines.append(f"| LLM {label} | {total / n:.6f} | {total / n * 1000:.4f} |")
    lines += [
        "| embedding bge-m3 (локально, CPU) | 0 | 0 |",
        "| rerank bge-reranker-v2-m3 (локально, CPU) | 0 | 0 |",
        "| LLM-as-judge (відсутній) | 0 | 0 |",
        f"| **Разом** | {sum(totals.values()) / n:.6f} | {sum(totals.values()) / n * 1000:.4f} |",
    ]
    return lines


def records_section(records: list[Record], runs: list[RunStats]) -> list[str]:
    ok = [r for r in records if not r.error]
    lines = [f"Records: {len(records)} ({len(records) - len(ok)} with error, excluded)", ""]
    cold = [r for r in ok if r.cold]
    warm_stream = [r for r in ok if r.mode == "stream" and not r.cold]
    lines += [
        STAT_HEADER,
        stat_row("TTFT stream warm, s", [r.ttft_s for r in warm_stream if r.ttft_s is not None]),
        stat_row("e2e stream warm, s", [r.e2e_s for r in warm_stream if r.e2e_s is not None]),
        "",
        "Cold (first call of the session, excluded from warm): "
        + (", ".join(f"{r.query_id}: ttft={r.ttft_s} e2e={r.e2e_s}" for r in cold) or "none"),
    ]

    hit_calls = [r for r in ok if r.mode == "cache_hit"]
    hits = [r for r in hit_calls if r.cached]
    eligible = {r.query_id for r in hits}
    misses = [r for r in ok if r.mode == "cache_miss" and r.query_id in eligible]
    lines += [
        "",
        f"Cache: {len(hits)}/{len(hit_calls)} warm calls were hits; cacheable queries observed: {len(eligible)}"
        f" of {len({r.query_id for r in ok})}",
        STAT_HEADER,
        stat_row("e2e cache MISS (full run), s", [r.e2e_s for r in misses if r.e2e_s is not None]),
        stat_row("e2e cache HIT, s", [r.e2e_s for r in hits if r.e2e_s is not None], 3),
    ]

    by_run = {r.run_id: r for r in runs}
    per_query: dict[str, list[float]] = {}
    for r in ok:
        if r.mode == "stream" and r.run_id in by_run:
            per_query.setdefault(r.query_id, []).append(by_run[r.run_id].cost)
    query_cost = {q: mean(costs) for q, costs in per_query.items()}
    if query_cost:
        share = sum(1 for q in query_cost if q in eligible) / len(query_cost)
        lines += [
            "",
            f"Mean cost per request (all queries): {mean(list(query_cost.values())):.6f} USD; "
            f"cacheable share of queries: {share:.0%}; mean cost of cacheable queries: "
            f"{num(mean([c for q, c in query_cost.items() if q in eligible]), 6)}; "
            f"of non-cacheable: {num(mean([c for q, c in query_cost.items() if q not in eligible]), 6)}",
            "",
            "| hit-rate (для cacheable) | USD / 1000 запитів | Δ до 0% |",
            "|---|---|---|",
        ]
        base = mean(list(query_cost.values())) * 1000
        for h in (0.0, 0.3, 0.5, 0.7):
            scenario = mean([c * (1 - h) if q in eligible else c for q, c in query_cost.items()]) * 1000
            lines.append(f"| {h:.0%} | {scenario:.4f} | {(scenario / base - 1):+.1%} |")
        lines.append("hit-rate синтетичний (повтор тих самих запитів), не гарантія реального трафіку.")
    return lines


def build_report(runs: list[RunStats], records: list[Record] | None, rag_text: str | None) -> str:
    lines = trace_section(runs)
    if rag_text:
        lines += rag_section(runs, rag_text)
    lines += cost_section(runs)
    if records:
        lines += ["", "## Live records", ""] + records_section(records, runs)
    return "\n".join(lines)


def read_text(path: Path) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def report_command(args: argparse.Namespace) -> None:
    prices: Prices = DEFAULT_MODEL_PRICES
    runs = load_traces(Path(args.traces), prices)
    if args.answers_only:
        runs = [r for r in runs if r.stop_reason == "answer"]
    records = load_records(Path(args.records))[1] if args.records else None
    rag_text = read_text(Path(args.rag_log)) if args.rag_log else None
    print(build_report(runs, records, rag_text))


# --------------------------------------------------------------------------- live run


def sse_call(base_url: str, assistant_id: str, text: str) -> Record:
    body = {"assistant_id": assistant_id, "thread": {"messages": [{"role": "user", "content": text}]}}
    started = time.perf_counter()
    rec = Record("", "stream", False, None, None, False, None, None)
    event = ""
    with requests.post(
        f"{base_url}/threads/runs/stream", json=body, headers=HEADERS, stream=True, timeout=180
    ) as resp:
        if resp.status_code != 200:
            rec.error = f"HTTP {resp.status_code}: {resp.text[:200]}"
            return rec
        resp.encoding = "utf-8"
        for line in resp.iter_lines(decode_unicode=True):
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:])
                if event == "run_started":
                    rec.run_id, rec.trace_id = data["run_id"], data["trace_id"]
                elif event == "delta" and rec.ttft_s is None:
                    rec.ttft_s = time.perf_counter() - started
                elif event == "run_completed":
                    rec.e2e_s = time.perf_counter() - started
                    break
                elif event == "error":
                    rec.error = str(data.get("error"))
                    break
    return rec


def cache_call(base_url: str, assistant_id: str, text: str, mode: str) -> Record:
    body = {"assistant_id": assistant_id, "thread": {"messages": [{"role": "user", "content": text}]}}
    started = time.perf_counter()
    resp = requests.post(f"{base_url}/threads/runs", json=body, headers=HEADERS, timeout=180)
    e2e = time.perf_counter() - started
    rec = Record("", mode, False, None, e2e, False, None, resp.headers.get("X-Trace-Id"))
    if resp.status_code != 200:
        rec.error = f"HTTP {resp.status_code}: {resp.text[:200]}"
        return rec
    data = resp.json()
    rec.cached = bool(data.get("cached"))
    rec.run_id = data.get("id")  # a hit creates no run
    return rec


def collect_rag_log(since_epoch: float, out_path: Path) -> bool:
    since = datetime.fromtimestamp(since_epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        done = subprocess.run(
            ["docker", "compose", "logs", "--no-color", "--no-log-prefix", "--since", since, "rag-api"],
            cwd=ROOT, capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"rag log not collected: {exc}", file=sys.stderr)
        return False
    if done.returncode != 0:
        print(f"rag log not collected: {done.stderr.strip()}", file=sys.stderr)
        return False
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(done.stdout)
    return True


def git_sha() -> str:
    done = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return done.stdout.strip() or "unknown"


def run_command(args: argparse.Namespace) -> None:
    if not os.environ.get("OPENAI_API_KEY") and not (run_tasks.ASSISTANT_DIR / ".env").exists():
        sys.exit("No OPENAI_API_KEY in the environment and no assistant/.env (see evals/README.md).")
    os.environ["STREAM_CHUNK_DELAY_S"] = "0"  # else asyncio.sleep(0.02) x ~100 words inflates SSE e2e by ~2 s
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bench_dir = RESULTS_DIR / f"bench-{stamp}"
    bench_dir.mkdir(parents=True, exist_ok=True)
    with open(EVALS_DIR / "benchmark_queries.yaml", encoding="utf-8") as f:
        queries = yaml.safe_load(f)["queries"]

    started_wall = time.time()
    records: list[Record] = []
    proc, base_url = run_tasks.start_assistant("", 8, bench_dir)
    try:
        for q in queries:
            assistant_id = run_tasks.create_assistant(base_url, q.get("tools", []))
            calls = [("stream", args.runs)]
            if q.get("cache"):
                calls += [("cache_miss", 1), ("cache_hit", args.warm_hits)]
            for mode, count in calls:
                for _ in range(count):
                    rec = (
                        sse_call(base_url, assistant_id, q["input"])
                        if mode == "stream"
                        else cache_call(base_url, assistant_id, q["input"], mode)
                    )
                    rec.query_id, rec.mode = q["id"], mode
                    rec.cold = not records  # the very first call of the session
                    records.append(rec)
                    print(f"[{q['id']}] {mode} e2e={rec.e2e_s} ttft={rec.ttft_s} cached={rec.cached} {rec.error or ''}")
    finally:
        run_tasks.stop_assistant(proc)

    rag_collected = collect_rag_log(started_wall, bench_dir / "rag.log")
    model = os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
    meta = {
        "model": model,
        "date": datetime.now(UTC).isoformat(),
        "git_sha": git_sha(),
        "reranker_candidates": os.environ.get("RERANKER_CANDIDATES", "unknown (set in the rag container)"),
        "prices_per_1m": DEFAULT_MODEL_PRICES.get(model),
        "rag_restarted": args.rag_restarted,
        "rag_log_collected": rag_collected,
        "runs": args.runs,
        "warm_hits": args.warm_hits,
        "trace_dir": str(bench_dir),
    }
    out = RESULTS_DIR / f"benchmark-{stamp}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "records": [asdict(r) for r in records]}, f, ensure_ascii=False, indent=2)
    print(f"Wrote {out}\nReport: python benchmark.py report --traces {bench_dir} --records {out} --rag-log {bench_dir / 'rag.log'}")


# --------------------------------------------------------------------------- self-check


def selfcheck() -> None:
    assert pct(list(range(1, 11)), 50) == 5 and pct(list(range(1, 11)), 99) == 10 and math.isnan(pct([], 50))
    assert rag_timings("x Vector search: 20 candidates in 120 ms\nRerank: 20 candidates in 6000 ms\n") == ([120.0], [6000.0])

    prices: Prices = {"gpt-4o-mini": {"input": 0.15, "output": 0.6, "cache": 0.075}}
    model = "gpt-4o-mini"
    events = [
        {"ts": 100.0, "run_id": "r1", "type": "run_start"},
        {"ts": 101.0, "run_id": "r1", "type": "model_call", "model": model, "input_tokens": 1000, "output_tokens": 100,
         "cached_tokens": 600, "latency_ms": 1000, "cost_usd": 0.0},
        {"ts": 107.0, "run_id": "r1", "type": "tool_call", "tool": SEARCH_TOOL},
        {"ts": 107.5, "run_id": "r1", "type": "tool_call", "tool": "get_user_balance"},
        {"ts": 108.5, "run_id": "r1", "type": "model_call", "model": model, "input_tokens": 1500, "output_tokens": 50,
         "cached_tokens": 0, "latency_ms": 800, "cost_usd": 0.0},
        {"ts": 108.5, "run_id": "r1", "type": "run_end", "stop_reason": "answer", "cost_usd": 0.0},
    ]
    run = parse_run(events, prices)
    assert run is not None and run.stop_reason == "answer"
    assert abs(run.e2e_s - 8.5) < 1e-9
    assert run.model_ms == [1000.0, 800.0]
    assert abs(run.search_ms[0] - 6000) < 1e-6 and abs(run.tool_ms[0] - 500) < 1e-6
    # call 1: 400*0.15 + 600*0.075 + 100*0.6 = 165 ; call 2: 1500*0.15 + 50*0.6 = 255 (USD per 1M)
    assert abs(run.cost - 420e-6) < 1e-12, run.cost
    assert parse_run(events[:-1], prices) is None  # no run_end -> skipped

    rec = Record("q1", "stream", False, 5.0, 5.0, False, "r1", "t")
    hit = Record("q1", "cache_hit", False, None, 0.01, True, None, "t")
    text = build_report([run], [rec, hit], "Vector search: 20 candidates in 100 ms\nRerank: 20 candidates in 5000 ms")
    assert "hit-rate" in text and "MCP/HTTP overhead p50" in text and "| 70% |" in text
    print("selfcheck ok")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="live measurement")
    run_p.add_argument("--runs", type=int, default=3, help="stream runs per query (uncached path)")
    run_p.add_argument("--warm-hits", type=int, default=3, help="cache hits per cacheable query")
    run_p.add_argument("--rag-restarted", action="store_true", help="record that `docker compose restart rag-api mcp` preceded the run")
    report_p = sub.add_parser("report", help="offline aggregation")
    report_p.add_argument("--traces", required=True, help="dir with <run_id>.jsonl traces")
    report_p.add_argument("--records", help="benchmark-<ts>.json from `run`")
    report_p.add_argument("--rag-log", help="rag container log (bench-<ts>/rag.log)")
    report_p.add_argument("--answers-only", action="store_true", help="only runs with stop_reason=answer")
    sub.add_parser("selfcheck", help="asserts on a synthetic trace")
    args = parser.parse_args()
    {"run": run_command, "report": report_command, "selfcheck": lambda _: selfcheck()}[args.command](args)


if __name__ == "__main__":
    main()

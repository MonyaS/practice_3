# Evals

Live-integration eval suite for the whole `assistant → mcp → rag` stack. `tasks.yaml` has 21 tasks
covering the categories from `tasks/00-overall-plan.md` §Evals (no-tool, single/multi tool, retry on a
weak match, not-in-corpus, FAULTS=timeout/503/schema/403, action confirm/decline/idempotency, missing
parameter, prompt injection in a document, conflicting document versions, step budget, feedback
changing a later answer).

## Prerequisites

```bash
cd .. && make up                                            # postgres, rag, mysql, mcp (assistant not needed here)
make ingest                                                  # index fixtures/corpus into knowledge_base "policies"
cp assistant/.env.example assistant/.env                     # fill a real OPENAI_API_KEY
```

`run_tasks.py` spawns its own short-lived `assistant` process per `(FAULTS, MAX_STEPS)` group (SQLite,
one dedicated port) — it does not use the `assistant` service from the root `docker-compose.yml`, only
the `mcp`/`rag` it talks to.

## Run

```bash
../assistant/.venv/bin/python run_tasks.py            # all tasks, 3 runs each
../assistant/.venv/bin/python run_tasks.py --only no_tool_greeting,one_tool_order_status --runs 1
```

Writes `results/<task_id>_run<N>.json` per attempt and `results/summary.json` (pass rate overall, per
category, per task, with every failing run's check detail). `REPORT.md` is written from that file.

## Benchmark (HW4 крок 2: затримка і вартість)

`benchmark.py` міряє час/гроші на 22 чистих запитах з `benchmark_queries.yaml` (не коректність — це `run_tasks.py`).
Потрібні: `make up` + `make ingest`, живий Redis (`docker compose up -d redis`, rate limit/бюджет/кеш), ключ у `assistant/.env`.
Для холодного першого запиту спершу `docker compose restart rag-api mcp`.

```bash
../assistant/.venv/bin/python benchmark.py run --runs 3 --warm-hits 3 --rag-restarted   # пише results/benchmark-<ts>.json + bench-<ts>/
../assistant/.venv/bin/python benchmark.py report --traces results/bench-<ts> --records results/benchmark-<ts>.json --rag-log results/bench-<ts>/rag.log
../assistant/.venv/bin/python benchmark.py selfcheck                                      # offline asserts; `report --traces <dir>` теж працює без мережі
```

Орієнтовна вартість `run`: ~77 run-ів (22 × 3 stream + 11 cache-miss) × ≈$0.0003 ≈ <$0.05 на gpt-4o-mini; cache-hit-и безкоштовні.

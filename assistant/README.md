# Assistant app

Microservice for providing assistant ai services.
Storing prompts, history and ai functions.

## Installation

Start the web server (FastAPI + uvicorn; needs Redis, `REDIS_URL`). Interactive docs: `GET /docs`.

```bash
bash start.sh
```

## API Reference

#### Add assistant

```http
POST {{host}}/assistants
Accept: application/json, text/plain, */*
Authorization: Bearer {{token}}
Content-Type: application/json
X-PyCharm: true

{
    "name": "Storyteller",
    "alias": "storyteller",
    "provider": "openai",
    "model": "gpt-4o-mini",
    "prompts": [{"language": "en", "text": "Read the story and answer the questions in detail."}]
}
```

#### Create thread and run

```http
POST {{host}}/threads/runs
Accept: application/json, text/plain, */*
Authorization: Bearer {{token}}
Content-Type: application/json
X-PyCharm: true

{
    "assistant_id": "assistant_3a8233b7-a6e2-4a0b-b5b5-45e255896bac",
    "thread": {
        "messages": [
            {
                "role": "user",
                "content": "Explain deep learning to a 5 year old."
            }
        ],
        "metadata": {}
    },
    "model": "gpt-5"
}
```

#### Get list of messages

```
GET List messages
@thread_id =thread_abc123
GET {{host}}/threads/{{thread_id}}/messages
Accept: application/json, text/plain, */*
Authorization: Bearer {{token}}
Content-Type: application/json
X-PyCharm: true
```

## Hardening (HW4)

Auth below: `-H "Authorization: Bearer $TOKEN"`; `$A` is an assistant id.

```bash
# cached/limited chat; 429 + Retry-After on rate limit or daily budget
curl -X POST $HOST/threads/runs -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"assistant_id":"'$A'","thread":{"messages":[{"role":"user","content":"Which sites can I buy from?"}]}}'
# SSE stream: run_started, delta..., run_completed (or error)
curl -N -X POST $HOST/threads/runs/stream -H "$AUTH" -H 'Content-Type: application/json' -d '{...same body...}'
# background job: 202 {"job_id"}, then poll
curl -X POST $HOST/jobs -H "$AUTH" -H 'Content-Type: application/json' -d '{...same body...}'
curl $HOST/jobs/$JOB_ID -H "$AUTH"   # pending | running | done {run, answer} | failed {error}
curl $HOST/metrics                    # Prometheus, no auth
```

Every chat response carries `X-Trace-Id`; the request trace is `<TRACE_DIR>/requests/<trace_id>.jsonl`
(sha256 + length of the input, never raw text) and links to the run trace via `run_linked`.

### Architecture

```
client -> gateway (FastAPI: auth, trace_id, rate limit, daily budget, cache, metrics)
            -> reasoning (agent_loop: max steps/tokens/USD, tool_layer: retry/idempotency/confirm)
                 -> retrieval (MCP -> rag)            -> memory (MySQL: threads, facts, summaries)
            -> failover (primary LLM -> Gemini via FALLBACK_MODEL)
Redis: rl:*, budget:*, cache:*, job:*        /metrics: latency, errors, cache, blocks, budget gauge
```

### Limits

- Rate limit: fixed 1-minute window per assistant, `assistants.rate_limit_per_min` (NULL = `RATE_LIMIT_PER_MIN`, 0 = off).
- Daily budget: `assistants.daily_budget_usd` (NULL = `DAILY_BUDGET_USD`, 0 = off), UTC day; if the model has no price,
  tokens against `DAILY_BUDGET_TOKENS` are counted instead. Cost is charged by the model that actually answered
  (fallback included). Both limits answer 429; the budget `Retry-After` is the time to UTC midnight.
- Alert: when used/limit >= `ALERT_BUDGET_RATIO` (0.8) a `budget_alert` warning is logged and the
  `assistant_budget_used_ratio` gauge is set. Addressee: the service owner on duty (log/Prometheus alert rule).
  Action: raise the assistant's budget or find the heavy caller by `trace_id`; at 100% requests get 429.

### Cache: what is and is not cached

Only a stateless `POST /threads/runs` (no `thread.metadata.user_id`) whose run completed and executed only
tools from `CACHEABLE_TOOLS` (read-only, deterministic). The key includes payload, assistant, model, prompts+tools hash,
`CACHE_VERSION` and the UTC day (the prompt has `{current_date}`). NOT cached: runs with side-effect or per-user tools
(`get_packages_list`, balance, `cancel_*`...), any user-bound thread, failed/incomplete/awaiting-confirmation runs, `/confirm`,
streaming and jobs. A hit costs no thread, rate-limit slot or budget. Bump `CACHE_VERSION` after prompt/tool changes.

### Jobs

`POST /jobs` uses FastAPI `BackgroundTasks` + Redis status (`job:{id}`, TTL `JOB_TTL_S`). A restart loses pending/running
jobs (the key stays `pending`/`running` until TTL). Needs a real queue if that matters.

### Guardrails and threat model

Lethal trifecta: private data (user parcels via MCP) + untrusted content (KB documents, tool output, user text) +
a way to act/leak (side-effect tools, answers). We break the combination: side effects need explicit confirmation and are
idempotent; tool output is sanitized before the model sees it; PII is masked before it reaches the LLM and logs.

- PII (email, `+380XXXXXXXXX`/`0XXXXXXXXX`, 10-digit ІПН; parcel ids such as `MGRMY...` are kept) is masked in model input,
  tool results and traces. A bare 10-digit number is treated as an ІПН (known false positive).
- Injection (EN+UA patterns, e.g. "ignore previous instructions"): in tool results the line is replaced with
  `[redacted: possible prompt injection]`; in user text it is flagged and counted only (not blocked). Pattern lists are a
  heuristic, not a guarantee.

### Fallback

`FALLBACK_MODEL` (Gemini, needs `GEMINI_API_KEY`, non-Gemini primary) is wired with `with_fallbacks`. `FAULTS=llm_down`
makes the primary fail; the run still answers via Gemini. Without the key there is no fallback.

## Configuration

All settings come from environment variables, see `.env.example`. Default provider is OpenAI
(`LLM_PROVIDER`, `OPENAI_API_KEY`); Gemini / Anthropic are optional extras (`pdm install -G gemini`).
The DB is MySQL (`DATABASE_URL`, or `DB_*`); Redis (`REDIS_URL`) holds limits, cache and jobs. Auth is a single Bearer token (`AUTHORIZATION_TOKEN`).

Do not commit real keys. **All secrets that were ever listed in the old `.env`/defaults of this repo
(Gemini, Sentry, MCP, DB password, OpenAI) are compromised: rotate them.**

## Agent loop

A hand-written loop (`apps/ai_agent/agent_loop.py`): `model.bind_tools()` + `while`, with limits
`MAX_STEPS`, `MAX_TOKENS`, `BUDGET_USD`, `REQUEST_TIMEOUT_S`. A run ends with one of the stop reasons
`answer | max_steps | budget | timeout | error`, or pauses with `requires_action`.
Run statuses: `completed`, `incomplete` (`incomplete_details.reason`), `fail`, `requires_action`.
`runs.usage` = `{input_tokens, output_tokens, cached_tokens, total_tokens, cost_usd, steps}`.
Every run writes a JSON-lines trace to `TRACE_DIR/<run_id>.jsonl` (`evals/results/`).

Tool layer: timeout per call, read-only tools are retried (1, 2, 4 s) on transient errors, side-effect tools
(`tool.metadata["side_effect"]`) are never retried. `FAULTS=timeout,503,429,schema,dup,403` injects failures.

System prompt: the assistant prompt from the DB + known facts about the user + `additional_instructions`.

### Confirmation of side effects

A side-effect tool is not executed until the user confirms. The run stops with `status: "requires_action"`
and a `required_action` block (`tool`, `args`, `tool_call_id`, `idempotency_key`):

```http
POST {{host}}/threads/{{thread_id}}/runs/{{run_id}}/confirm
{"approve": true}
```

`approve: false` skips the call (the model is told it was rejected). A repeated call with the same
`thread + tool + args` is deduplicated through the `side_effect_log` table. 404 if the run is unknown,
409 if it is not waiting for confirmation. Sample: `rest/runs/confirm_run.http`.

**Known limit:** the `mcp/` server currently has only read-only tools, so in production this gate is never
triggered; it is covered by tests with local stub tools (`src/tests/test_side_effects.py`).

## Memory

Two kinds, both per `user_id` (`thread.metadata.user_id`; if the client sends none, a uuid4 is generated and
stored in the thread metadata at creation):

- **Facts** (`user_facts`: `user_id`, `key`, `fact`, `source` = `user|feedback`, `expires_at`).
  Stored when the user states something durable (the model calls the local tool `remember_fact(key, fact)`)
  or through feedback with a correction. The same `(user_id, key)` replaces the old fact. A fact lives
  `FACT_TTL_DAYS` (30) days from its last write; the freshest `FACTS_IN_PROMPT` (10) non-expired facts are put
  into the system prompt.
- **History summary.** When the context exceeds `SUMMARY_TRIGGER_TOKENS` (4000 tokens), everything except the
  last `SUMMARY_KEEP_MESSAGES` (6) messages is summarized by the model. The summary is saved as a `messages`
  row (`role=system`, `metadata={"type":"summary","kept_from":<message_id>}`). **Old messages are never
  deleted**: the model gets `[summary] + rows from kept_from`, the API still returns the full thread
  (summary rows are hidden unless `technical_messages=1`). If the summarization call fails, the full history is
  sent and the failure is logged.

Before / after:

```
user> My name is Olena, I live in Lviv.
bot>  Nice to meet you, Olena!           # model calls remember_fact("name", "The user's name is Olena.")
... a new thread of the same user_id, a week later ...
user> Where am I from?
bot>  You told me you live in Lviv.      # the fact is in the system prompt
```

## Feedback

```http
POST {{host}}/messages/{{message_id}}/feedback
{"rating": "good" | "bad", "correction": "optional, 1..2000 chars"}
```

Stored in `message_feedback`. `bad` with a `correction` also becomes a fact of the thread's user
(`key = feedback:<message_id>`, `source = feedback`), so the next request of the same `user_id` gets a
different system prompt:

```
user> How long is delivery?
bot>  7 days.
user> /bad Delivery takes 3 days.        # feedback -> fact "Delivery takes 3 days."
... next request of the same user ...
bot>  Delivery takes 3 days.
```

404 for an unknown message, 422 for an invalid body. Sample: `rest/messages/feedback.http`.

## CLI

```bash
python src/cli.py --assistant <assistant_id> --user-id me
```

Chat in the terminal; `/good`, `/bad <correction>` rate the last answer; side-effect confirmations are asked as `y/n`.

## Tests

```bash
pdm install -G test
pdm run pytest src/tests   # fakeredis, no network
```

Runs on SQLite in memory with a scripted fake model, no network. `test/` holds HTTP tests for a running instance.

## Global prompt variables

DB-stored key/value defaults substituted into prompt placeholders like `{office_address}`.
Applied to every agent prompt as a default; `thread.metadata.prompt_data` still overrides
them per thread. Managed via API — no deploy needed to change a value.

```http
GET {{host}}/prompt-variables            # list: { "object": "list", "data": [...] }
POST {{host}}/prompt-variables           # upsert by name: { "name": "...", "value": "..." }
DELETE {{host}}/prompt-variables/{name}  # 200 on delete, 404 if not found
```

Request samples: `rest/prompts/*_prompt_variable*.http`. Storage: `prompt_variables` table
(`name` VARCHAR(100) PK, `value` TEXT).

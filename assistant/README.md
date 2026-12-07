# Assistant app

Microservice for providing assistant ai services.
Storing prompts, history and ai functions.

## Installation

Start the web server (plain Flask + waitress).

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

## Configuration

All settings come from environment variables, see `.env.example`. Default provider is OpenAI
(`LLM_PROVIDER`, `OPENAI_API_KEY`); Gemini / Anthropic are optional extras (`pdm install -G gemini`).
The DB is MySQL (`DATABASE_URL`, or `DB_*`). Auth is a single Bearer token (`AUTHORIZATION_TOKEN`).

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

System prompt: `prompts/system/v1.md` (versioned, has a changelog) + the assistant prompt from the DB +
known facts about the user + `additional_instructions`.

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
pdm run pytest src/tests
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

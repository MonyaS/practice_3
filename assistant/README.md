# Assistant app

Microservice for providing assistant ai services.
Storing prompts, history, working with vector storages and ai fucntions.

## Installation

Start web server and listener worker.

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
    "instructions": "Ты получаешь текст-историю и список вопросов к ней. Твоя задача — внимательно прочитать текст, понять его содержание и ответить на вопросы максимально развёрнуто. Отвечай не односложно, а с пояснениями и рассуждениями, опираясь на детали из истории.",
    "name": "Расказчик",
    "alias": "storyteller",
    "model": "gpt-5-mini-2025-08-07",
    "file_ids":[
        "https://fs1-dev.itstep.org/api/v1/files/ED8TCILOdwUHXPSjo01uotP7Fn1q_Yrx"
    ]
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

## AI Usage Logging to Neuro

Direct calls to Gemini bypass the neuro HTTP gateway and are logged post-factum to `neuro` via
`NeuroService.add_logs()` for cost tracking in ai-dashboard.itstep.org. Calls routed through `NeuroChatModel`
(OpenAI, Claude, DeepSeek, Grok) are already logged by neuro and not duplicated.

**Required environment variables:**
- `NEURO_HOST` — neuro service URL (e.g., `https://neuro.itsrv.xyz`); required for cost tracking
- `NEURO_TOKEN` — Bearer token for neuro auth; if absent, logging fails silently and Gemini usage won't appear in dashboard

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

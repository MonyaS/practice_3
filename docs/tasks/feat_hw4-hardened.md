# feat: HW4 "Hardened Production System" — `assistant` сам стає gateway (Flask -> FastAPI)

Джерело вимог: PDF "Домашнє завдання 4" (кроки 1, 3, 4, 5; крок 2 — benchmark — див. `feat_hw4-benchmark.md`).
Правила проєкту: `CLAUDE.md` (без `itstep-*`, `os.getenv`/`python-dotenv`, `logging.getLogger`, без `_name`,
`from __future__ import annotations`, повна типізація без `Any`, `with open`, секрети лише з env, PDM для assistant).

**Скасовує** попередній варіант цього файлу (окремий `gateway/` на FastAPI) і **замінює** рішення
`assistant/docs/tasks/feat_assistant-rework.md` п.11/п.15 ("Flask + flask-cors + waitress", "marshmallow") —
підтверджено користувачем: повна міграція Flask -> FastAPI.

## Goal
Прибрати Flask: `assistant` стає FastAPI-сервісом і сам виконує роль API-шару (ключ, rate limit, бюджет, кеш,
SSE, фонові jobs, метрики) над незмінним агентним ядром. Додати fallback на Gemini та guardrails (PII, ін'єкції).
Бізнес-логіка (`agent_loop`, `tool_layer`, `ai_agent_class`, `sql_service`, `*_class.py`) не переписується —
міняється лише web-шар.

## Approach
- **Міграція першою, фічі після**, окремими перевіряємими кроками: спершу паритет (всі наявні тести зелені на
  FastAPI), потім нові можливості. Інакше регресію міграції не відрізнити від регресії фічі.
- **Flask-зв'язність уже мінімальна** (перевірено grep): `flask`/`request` є лише в `app.py`, 6 `urls.py`,
  `general/auth.py`, `general/validation.py`, `admin/auth.py` і Jinja-шаблонах. У `*_class.py`, `sql_service.py`,
  `ai_agent/*` Flask немає — ядро не чіпаємо.
- **`LLMAgent.invoke()/resume()` повертають Flask-кортеж `(dict, status)`** — лишаємо як є, у роутері тонкий
  хелпер `to_response(result)` -> `JSONResponse(body, status)`. Так `ai_agent_class.py` не міняється.
- **Звичайні CRUD/admin-роути — sync `def`** (FastAPI жене їх у threadpool; SQLAlchemy 1.x і sync `agent_loop`
  лишаються як є). **Чат-ендпоінти — `async def`** з async-Redis із `lifespan`; сам `llm.invoke()` викликається
  через `run_in_threadpool` (див. Open question 1 — це межа вимоги "async-клієнт").
- **Валідація:** Marshmallow -> Pydantic v2 у тих самих `docs.py` (імена файлів зберігаємо, щоб не ворушити імпорти).
  `model_dump()` передає у незмінну бізнес-логіку звичайний `dict`; для "modify"-схем `exclude_unset=True`
  (marshmallow не додавав відсутні ключі — `update_*` оновлюють лише передані поля).
  Формат помилки 422 зберігаємо: `{"error": "Validation error", "details": {поле: [повідомлення]}}`
  через `RequestValidationError`-handler (тести й клієнти на нього покладаються).
- **Обсяг (рішення користувача):** усі фічі лишаються в цьому PR — кеш, rate limit, daily budget, jobs, SSE, Gemini fallback,
  guardrails, `/metrics`, alert 80%.
- **Rate limit і budget — НА АСИСТЕНТА** (`AssistantModel.assistant_id`, PK таблиці `assistants`), не на ключ/сервіс.
  Лічильник у Redis ключується канонічним `assistant_id` (після резолву alias -> id: `get_assistants_from_filter` уже матчить і alias).
  Тому це **не** `Depends` на рівні роута (assistant_id лежить у body) — а виклик `check_rate_limit(redis, assistant)` /
  `check_budget(redis, assistant)` у хендлері одразу після 404-перевірки асистента, перед `LLMAgent(run_obj)`.
  Чат-роути: `POST /threads/runs`, `POST /threads/{thread_id}/runs`, `/runs/stream` (+ `/confirm` — теж гонить модель; assistant береться з run).
- **Ліміти — у БД, не в env.** Існує прецедент per-assistant налаштування: `AssistantModel.max_completion_tokens` (nullable, NULL = дефолт
  сервісу; міграція `c41d7b9e0a52`, прокинуто через `assistant_class.py`, `assistants/sql_service.py`, `assistants/docs.py`, адмінку).
  Схожих полів для rate limit/budget **немає** -> додаємо два нових nullable-стовпці за тим самим патерном; env — лише дефолт для NULL.
- **Бюджет вичерпано -> 429** (той самий статус, що й rate limit); різниця лише в тілі: `error: daily_budget_exceeded` vs `rate_limit_exceeded`.
- **Fallback:** `build_chat_model(...).with_fallbacks([gemini])` — `agent_loop.py` без змін
  (`RunnableWithFallbacks` прокидує `bind_tools`; перевірено в `langchain_core` 1.9.2 на попередньому етапі).
- Нічого зайвого: sync `redis` не потрібен, окремий HTTP-клієнт до assistant не потрібен (все in-process).

## Обсяг міграції (виміряно)
| Що | Кількість |
|---|---|
| Blueprint -> `APIRouter` | 6 (assistants 6 роутів, messages 6, runs 6, threads 5, prompts 7, **admin 36**) = 66 роутів |
| Marshmallow-схеми -> Pydantic | ~40 класів у 6 файлах (`general_docs` 8, `assistants` 8, `prompts` 8, `messages` 6, `runs` 6, `threads` 4); кастомні validators: `provider_validator`, `tool_item_validator`, `Range`/`OneOf`/`Length` |
| Flask-декоратори | `token_required`, `basic_auth_required`, `body`, `arguments`, `with_error_redirect` -> `Depends` / exception handlers |
| Jinja-шаблони | 13 html; ~45 `url_for('.endpoint', ...)` + `request.path`/`request.args` у `base.html`; 2 `app_template_filter` |
| Глибока залежність від Flask у бізнес-логіці | **немає** |
| Тести на Flask test client | 12 файлів у `src/tests` (+ `conftest.client`, `helpers.py`, `test_validation.py` будує власний `Flask`) |
| `assistant/test/` | 5 файлів, **не** Flask test client: живі тести через `requests` проти запущеного сервера — міграції коду не потребують |
| Файлів зачіпається | ~45 modify, ~14 create (див. нижче) |

Підводні камені (врахувати на кроках):
1. **Порядок роутів:** `POST /threads/runs` має реєструватись **до** `POST /threads/{thread_id}` (Flask віддавав
   перевагу статичному сегменту, Starlette — порядку). Те саме для `.../runs/stream` перед `.../runs/{run_id}`.
   `include_router`: runs перед threads, як зараз у `app.py`. Додати регресійний тест.
2. **500-відповіді:** зараз `return json.dumps({...}), 500` — це `text/html` рядок. У FastAPI — `JSONResponse`
   (контент той самий, content-type стає `application/json`). Задокументувати як навмисну дрібну зміну.
3. **Redirect:** `RedirectResponse(status_code=302)` (дефолт FastAPI 307; тести адмінки перевіряють 302).
4. **Form (`request.form`) в адмінці:** `actions.*` споживають `form.get(...)` — `async`-залежність
   `form_data(request)` віддає Starlette `FormData` (має `.get`), хендлери лишаються sync `def`. Потрібен `python-multipart` (уже в lock).
5. **`url_for('.admin_x')`** -> `request.url_for('admin_x', ...)` (імена без крапки), `request.path` -> `request.url.path`,
   `request.args` -> `request.query_params`; `url_for` у `with_error_redirect`.
6. **Auth-відповіді:** 401 `{"message","data","error"}` (Bearer) і `WWW-Authenticate: Basic realm="assistant admin"` (admin) — зберегти.
7. **Запуск:** `if __name__ == "__main__": uvicorn.run(app, ...)` — щоб `main.py`, `evals/run_tasks.py`
   (`python src/app.py`), `start.sh`, Dockerfile `CMD` працювали без змін. `ENV in (local, dev)` -> `reload`/127.0.0.1.

## Repositories affected

### `assistant/` (Flask -> FastAPI)
**Create:**
- `src/apps/general/errors.py` — handlers: `RequestValidationError` -> 422 (формат вище), `Exception` -> JSON 500, `to_response(result)`
- `src/apps/general/redis_client.py` — `redis.asyncio` клієнт у `lifespan`, `get_redis()` (ціль для `dependency_overrides`)
- `src/apps/general/rate_limit.py` — `check_rate_limit(redis, assistant)`: ключ `rl:{assistant_id}:{minute}`; ліміт =
  `assistant.rate_limit_per_min` або `RATE_LIMIT_PER_MIN` якщо NULL; `INCR`+`EXPIRE` в одній `pipeline(transaction=True)`;
  перевищення -> 429 `{"error": "rate_limit_exceeded"}` + `Retry-After`
- `src/apps/general/budget.py` — добовий бюджет на асистента: ключ `budget:{assistant_id}:{YYYYMMDD UTC}`; pre-check перед run,
  `INCRBYFLOAT` після (`usage.cost_usd`; якщо ціна моделі невідома — по `total_tokens` проти `DAILY_BUDGET_TOKENS`);
  ліміт = `assistant.daily_budget_usd` або `DAILY_BUDGET_USD` якщо NULL; вичерпано -> **429** `{"error": "daily_budget_exceeded"}` +
  `Retry-After` до UTC-півночі; експорт used-ratio (по асистенту) для alert
- `src/apps/runs/streaming.py` — SSE (`StreamingResponse`, `text/event-stream`): події `run_started`, `delta` (відповідь,
  вже готова: `llm.invoke()` виконується повністю, потім відповідь ріжеться по словах із затримкою `STREAM_CHUNK_DELAY_S` між чанками —
  `agent_loop.py` НЕ чіпаємо, лишається `.invoke()`; rate limit/budget перевіряються до старту стріму, 429 — звичайною JSON-відповіддю до `run_started`), `run_completed` (run dict + `trace_id`), `error`
- `src/apps/runs/cache.py` — ключ = sha256(нормалізований запит + assistant_id + model + hash(вибраного prompt-тексту+tools)
  + `CACHE_VERSION`); кешуємо лише `POST /threads/runs` без `user_id`/пам'яті, `stop_reason=answer`, tools ⊆ `CACHEABLE_TOOLS`;
  TTL; ніколи помилки/`requires_action`/incomplete
- `src/apps/jobs/urls.py`, `src/apps/jobs/docs.py` — `POST /jobs` -> 202 + `job_id` (`BackgroundTasks`),
  `GET /jobs/{id}` (pending/running/done/failed; статус у Redis з TTL; 404 після TTL)
- `src/apps/general/metrics.py` + `GET /metrics` (prometheus-client): latency histogram, requests by status, 429/budget-блоки,
  guardrail-блоки, частка "не знаю", gauge budget-used і in-flight jobs; `check_budget_alert(ratio) -> str | None` (>=80%) + structured log
- `src/apps/general/request_trace.py` — request-level JSONL-трасер на базі наявного `Tracer`: `request_received`, `rate_limit_check`,
  `cache_check`, `guardrails`, `run_linked(run_id)`; `trace_id` у заголовку `X-Trace-Id`; **без сирого тексту** (sha256 + довжина)
- `src/apps/ai_agent/guardrails.py` — `mask_pii` (UA телефон `+380\d{9}`/`0\d{9}`, ІПН 10 цифр, email; межі слів, не чіпати трек `MGRMY…`),
  `looks_like_injection`, `sanitize_tool_result` (EN+UA правила -> `[redacted: …]`)
- `src/apps/admin/deps.py` — `form_data` async-залежність
- `src/migrations/versions/<rev>_add_assistant_rate_limit_budget.py` — `down_revision = "c41d7b9e0a52"` (поточна голова); дві `add_column` на `assistants` (див. "Зміни схеми БД")
- `src/tests/test_rate_limit.py`, `test_budget.py`, `test_cache.py`, `test_streaming.py`, `test_jobs.py`, `test_guardrails.py`,
  `test_fallback.py`, `test_metrics_alert.py`, `test_route_order.py`

**Modify (міграція):**
- `pyproject.toml`, `pdm.lock`, `Dockerfile` — див. "Залежності"
- `src/app.py` — `FastAPI(lifespan=...)`, `CORSMiddleware`, `include_router` x6 (порядок!), `/health`, handlers, `uvicorn.run`
- `src/apps/{assistants,messages,runs,threads,prompts}/urls.py` — `Blueprint` -> `APIRouter`, `jsonify`/кортежі -> `JSONResponse`/`HTTPException`-handler,
  `Depends(auth.token_required)`; імена змінних `*_blueprint` -> `*_router` (оновити імпорти в `app.py`)
- `src/apps/{general/general_docs,assistants,messages,prompts,runs,threads}/docs.py` — Marshmallow -> Pydantic v2
- `src/apps/general/auth.py` — `token_required` як `Depends` (єдиний `AUTHORIZATION_TOKEN`, як зараз; ліміти не залежать від ключа)
- `src/apps/general/validation.py` — прибрати `body`/`arguments`/`invalid`; **лишити `merge_metadata`** (імпортується в 4 модулях бізнес-логіки)
- `src/apps/admin/{urls,auth}.py` — `APIRouter`, `Jinja2Templates`, filters `ts`/`tool_names` через `templates.env.filters`,
  `HTTPBasic`-залежність, `with_error_redirect` на `request.url_for`/`Referer`
- `src/apps/admin/templates/admin/*.html` (13) — `url_for` без крапки, `request.url.path`, `request.query_params`
- `src/config/config.py` — `RATE_LIMIT_PER_MIN`, `DAILY_BUDGET_USD`, `DAILY_BUDGET_TOKENS` (**дефолти для асистентів з NULL у БД**), `REDIS_URL`,
  `CACHE_TTL_S`, `CACHE_VERSION`, `CACHEABLE_TOOLS`, `JOB_TTL_S`, `ALERT_BUDGET_RATIO`, `STREAM_CHUNK_DELAY_S`, `FALLBACK_MODEL` (провайдер фіксований — Gemini); `ENV`-коментар про waitress -> uvicorn
- `.env.example`, `README.md` (Flask/waitress -> FastAPI/uvicorn; нові env, curl, threat model, діаграма, cache/jobs/PII/injection/alert)

**Modify (фічі):**
- `src/sql_services/models.py` — `AssistantModel`: `rate_limit_per_min = Column(Integer, nullable=True)`, `daily_budget_usd = Column(Float, nullable=True)` (коментар як у `max_completion_tokens`: NULL = дефолт з env)
- `src/apps/assistants/assistant_class.py` — поля в `__init__`, `from_data` (`data.get(...)`), `from_model`, обидва `to_dict` (як `max_completion_tokens`, рядки ~26/39/65/121/142/161)
- `src/apps/assistants/sql_service.py` — прокинути обидва поля в `AssistantModel(...)` при створенні (~рядок 36); `update_assistant` працює через `update_data` — нічого додаткового
- `src/apps/assistants/docs.py` — `CreateAssistantRequest`/`ModifyAssistantRequest`/response: `rate_limit_per_min: int | None` (`ge=1`), `daily_budget_usd: float | None` (`ge=0`) — поряд з `max_completion_tokens` (~рядки 123/222; у Pydantic-версії)
- `src/apps/admin/actions.py` + `templates/admin/assistants.html` — два `optional_int`/`optional_float` поля у формі асистента (як `max_completion_tokens`, `actions.py:92`)
- `src/apps/runs/urls.py` — rate-limit/budget/cache `Depends`, `async def` чат-роути (`run_in_threadpool`), `/runs/stream`, `/confirm` у ліміті
- `src/apps/ai_agent/chat_model.py` — `with_fallbacks([build_chat_model("gemini", FALLBACK_MODEL)])` лише коли `FALLBACK_MODEL` заданий
  і primary не Gemini; `AlwaysDown(BaseChatModel)` для `FAULTS=llm_down`
- `src/apps/ai_agent/agent_loop.py` — маскована копія `history` перед `self.model.invoke(history)` (~рядок 217); DB/`new` не чіпати
- `src/apps/ai_agent/tool_layer.py` — в `execute()` `sanitize_tool_result` -> `mask_pii` над `outcome.text` один раз до tracer/повернення; не логувати сирий `%r` у `finish_raw`
- `src/apps/ai_agent/ai_agent_class.py` — лише якщо `build_model` потребує другого провайдера (мінімально)
- `assistant/docs/tasks/feat_assistant-rework.md` — примітка "п.11/п.15 замінено FastAPI, див. feat_hw4-hardened.md"

**Delete:** немає файлів; з залежностей — `flask`, `flask-cors`, `waitress`, `marshmallow`.

### Тести (міграція — окремий підпункт)
**A. `assistant/src/tests/` (12 файлів на Flask test client) -> Starlette `TestClient`:**
- `conftest.py`: `client` = `TestClient(app, follow_redirects=False)`; fixture `redis` = `fakeredis` через `dependency_overrides[get_redis]`; `FAULTS`/`DATABASE_URL=sqlite://` лишаються
- Механічно: `.get_json()` -> `.json()`, `.get_data(as_text=True)` -> `.text`, `response.location` -> `response.headers["location"]`,
  `data="{not json", content_type=...` -> `content="{not json", headers={"content-type": "application/json"}`
- Файли: `helpers.py`, `test_auth`, `test_admin_chat`, `test_admin_prompts`, `test_agent_loop`, `test_demo_side_effect`, `test_feedback`,
  `test_memory`, `test_prompt`, `test_reserved_metadata`, `test_side_effects`, `test_cascade` (через `client`-fixture)
- `test_validation.py` — **переписати**: мініап на `FastAPI` + Pydantic-модель, перевіряє той самий контракт (422 `Validation error`, `details` містить поле, query-параметри)
**B. `assistant/test/` (5 файлів, `requests` проти живого сервера):** код не мігрується (Flask test client там не використовується).
Лише прогнати проти запущеного uvicorn і зіставити форми відповідей (особливо 500-тіла з п.2).
**C. Нові тести** — файли вище; усі без мережі/реального Redis (`fakeredis`, `scripted()` модель, `dependency_overrides`).
**D. evals (live, поза CI):** `evals/tasks.yaml` — `fallback_provider_on_primary_down` (`faults: llm_down`, `stop_reason: answer`);
`evals/run_tasks.py` — передати `FALLBACK_MODEL`/`GEMINI_API_KEY` у `start_assistant`; наявний `injection_in_document_is_ignored` лишається зеленим.

### Корінь
- `docker-compose.yml` — сервіс `redis` (healthcheck), `assistant` `depends_on` redis, `REDIS_URL`
- `.env.example` — `REDIS_URL`, ліміти, `FALLBACK_MODEL`, `GEMINI_API_KEY`
- `Makefile` — без нового таргета (`make test` уже ганяє assistant)
- `.github/workflows/ci.yml` (новий) — джоби mcp / assistant (pdm) / rag (uv); без live-інфри
- `REPORT.md` — proof-секції: rate limit/budget, guardrails, fallback, alert

## Залежності (assistant, PDM)
- **Немає в `pdm.lock`:** `fastapi`, `redis`, `fakeredis`, `prometheus-client`, `langchain-google-genai`.
  **Вже є транзитивно:** `starlette`, `uvicorn`, `pydantic`, `httpx`, `python-multipart`, `sse-starlette`, `jinja2`, `anyio` (через `mcp<2`) — перевірити сумісність версій при `pdm lock`.
- Додати: `fastapi`, `uvicorn`, `pydantic>=2`, `redis`, `prometheus-client`, `jinja2`, `python-multipart`;
  test group: `fakeredis`, `httpx`.
- **Gemini:** `langchain-google-genai` зараз лише в extra `gemini` і **не залоканий**; `build_chat_model` уже знає `google_genai` + `GEMINI_API_KEY`.
  Перенести в default `dependencies` (fallback не має бути "опціональним"), `pdm lock`, дзеркально додати в `Dockerfile`.
- Прибрати: `flask`, `flask-cors`, `waitress`, `marshmallow`. `requests` лишається (`src/cli.py`, `assistant/test/`).

## Зміни схеми БД
**Потрібні** — per-assistant ліміти зберігаються в БД, не в глобальному env. Alembic, scope — єдина БД assistant (`alembic.ini`, `src/migrations`);
голова зараз `c41d7b9e0a52` (`add_assistant_max_completion_tokens`) — новий ревізіон від неї, той самий стиль (`upgrade`/`downgrade`).
- Таблиця `assistants`, 2 стовпці (обидва nullable, без default — NULL = "брати `RATE_LIMIT_PER_MIN` / `DAILY_BUDGET_USD` з env"; тому існуючі рядки валідні, backfill не потрібен):
  - `rate_limit_per_min` `Integer` NULL
  - `daily_budget_usd` `Float` NULL
- Індекси/FK: не потрібні. `downgrade()` — чистий `drop_column` x2.
- `Base.metadata.create_all(engine)` (SQLite у тестах) підхопить нові стовпці з моделі автоматично.
- Лічильники (поточне вікно rate limit, спожито за добу) — лише Redis з TTL; cache/jobs — теж Redis. MySQL зберігає тільки налаштування ліміту.

## Implementation steps
0. **База:** `pdm run pytest src/tests -q` на поточному Flask-коді — зафіксувати кількість зелених тестів (еталон паритету).
1. **Залежності:** `pyproject.toml` + `pdm lock` + `Dockerfile` (fastapi/uvicorn/pydantic/redis/…, Gemini в default; Flask-стек прибрати лише на кроці 5).
2. **Ядро web-шару:** `general/errors.py`, `general/auth.py` (Depends), `general/validation.py`, `app.py` (factory, CORS, `/health`, handlers, `uvicorn.run`) + мініап-тест `test_validation.py`.
3. **Роутери по одному** (кожен: `docs.py` -> Pydantic, `urls.py` -> `APIRouter`, його тести -> `TestClient`): assistants -> threads -> messages -> runs (порядок роутів!) -> prompts.
4. **Адмінка:** `admin/{auth,deps,urls}.py`, шаблони (13), тести `test_admin_*`.
5. **Гейт паритету:** прибрати Flask-залежності, повний `pdm run pytest src/tests -q` зелений = еталону кроку 0; `src/app.py` стартує, `/docs` (OpenAPI) відкривається; прогнати `assistant/test/` проти живого сервера.
6a. **Схема:** додати 2 стовпці в `AssistantModel` + alembic-ревізію; прокинути через `assistant_class`/`sql_service`/`docs.py`/адмінку; тест CRUD (створення/PATCH/читання обох полів, NULL за замовчуванням). Робиться після гейта паритету (крок 5), до логіки лімітів.
6. **Redis + ліміти (per-assistant):** `redis_client` у `lifespan`, `rate_limit.py`, `budget.py`, виклики в чат-хендлерах після резолву асистента; тести: 429+`Retry-After`; два асистенти не ділять лічильник; ліміт з БД перекриває env-дефолт; NULL -> env; скидання вікна; бюджет -> 429 `daily_budget_exceeded` (не `rate_limit_exceeded`).
7. **Streaming + кеш + jobs:** `streaming.py` (чанкінг готової відповіді по словах + `STREAM_CHUNK_DELAY_S`, у тестах = 0), `cache.py`, `jobs/`; тести (SSE-парсинг подій і порядку, hit/miss, не-кешування помилок/персональних tools, 202 -> done).
8. **Fallback (Gemini):** `FALLBACK_MODEL`, `with_fallbacks`, `AlwaysDown`/`llm_down`; тест (broken primary + `scripted()` secondary -> `answer`), eval-таска; `test_chat_model` без fallback не змінюється.
9. **Guardrails:** `guardrails.py` + проводка в `agent_loop`/`tool_layer`; маска видима в `ScriptedModel.seen`, у trace JSONL і `ToolMessage`; ін'єкція в tool-результаті редагується.
10. **Observability:** `request_trace.py`, `metrics.py` + `/metrics`, `check_budget_alert`; тест alert нижче/вище 80% і кореляції `trace_id` -> `run_id`.
11. **Docker/CI/docs:** compose (`redis`), `ci.yml`, README (діаграма retrieval/reasoning/memory/gateway/failover, threat model "lethal trifecta",
    що НЕ кешуємо і чому, поведінка jobs при рестарті, PII-правила, alert: умова/адресат/дія, curl), `REPORT.md`, `.env.example`.
12. **Верифікація:** `make test`; `docker compose up` + curl чат/stream/jobs/metrics/429; `cd evals && python run_tasks.py`.

## Критерії готовності
- Flask/marshmallow/waitress відсутні в коді й залежностях; усі 66 роутів відповідають тим самим шляхам/методами/статусами; формати 401 і 422 незмінні.
- `pdm run pytest src/tests -q` зелений (не менше тестів, ніж на кроці 0 + нові); `assistant/test/` проходить проти живого сервера.
- Невалідний body -> 422 (не 500); чат працює в JSON і SSE.
- Rate limit і бюджет — **незалежні для кожного асистента**; перевищення ліміту -> 429 `rate_limit_exceeded` + `Retry-After`; вичерпаний добовий бюджет -> **429** `daily_budget_exceeded`.
- Нова alembic-ревізія накочується/відкочується; `rate_limit_per_min`/`daily_budget_usd` читаються й змінюються через API та адмінку.
- Повторний ідентичний запит -> `cached: true`; помилки/`requires_action`/персональні tools не кешуються. `POST /jobs` -> 202, `GET /jobs/{id}` доходить до `done`.
- Телефон/ІПН замасковані в тому, що бачить модель, у trace JSONL та tool-виводі; request-trace без сирого тексту.
- `FAULTS=llm_down` + `FALLBACK_MODEL` -> `stop_reason=answer` (unit + eval). `/metrics` дає 4 сигнали; alert >=80% спрацьовує в тесті.
- `docker compose up` піднімає assistant+redis; CI зелений на чистому клоні.
- Коміти/push — лише за явною командою користувача (CLAUDE.md).

## Рішення користувача (закриті питання)
- **Обсяг:** усі фічі в цьому PR (cache, rate limit, budget, jobs, SSE, fallback, guardrails, metrics, alert) — колишнє п.8.
- **Ліміт/бюджет:** на кожного асистента (`assistant_id`), значення в БД (`assistants.rate_limit_per_min`, `assistants.daily_budget_usd`), env — дефолт для NULL — колишнє п.3 (API_KEYS більше не потрібні, прибрано).
- **Бюджет вичерпано:** 429 — колишнє п.2.
- **SSE:** чанкінг готової відповіді по словах із затримкою; `agent_loop.py` не змінюється; окремі роути `.../runs/stream` — колишнє п.4.
- **Async-клієнт:** `agent_loop.py` лишається sync; чат-роут — `async def` + async-Redis у `lifespan` + `run_in_threadpool(llm.invoke)`. `ainvoke`-шлях в `AgentLoop` не додається (ядро не чіпаємо).
- **Gemini:** `langchain-google-genai`, `FALLBACK_MODEL` дефолт — `gemini-3.6-flash` (підтверджено користувачем; увага — `gemini-3.5-flash` як окрема модель не існує, є лише `gemini-3.5-flash-lite`). Fallback вимикається, якщо primary сам Gemini (дефолт: ні).
- **Cost при fallback:** рахувати за реальною моделлю, що відповіла — `calculate_cost` бере `response_metadata["model_name"]` замість фіксованого primary, щоб per-assistant budget списувався коректно.
- **Кеш:** `CACHEABLE_TOOLS` = `search_in_knowledge_base`, `calculate_chargeable_weight`, `get_all_buyout_websites` (+ без tools); side-effect-інструменти (`metadata={"side_effect": True}`, напр. `cancel_demo_order`) і персональні/мінливі (`get_user_balance`, `get_packages_list`, `get_order_information`, факти пам'яті) ніколи не кешуються. Hit повертає `{cached: true, answer, usage: {}}` без створення thread, не списує бюджет і не рахується в rate limit.

## Risks
- **Мовчазні зміни контракту при Marshmallow -> Pydantic:** різниця `required`/`allow_none`/`load_default`, `exclude_unset` у modify-схемах, коерсія query-параметрів. Мітигація: тести паритету 422/200 на кожен роутер + прогін `assistant/test/`.
- **Порядок роутів** (`/threads/runs` vs `/threads/{id}`) — тихий 404/422 замість run; закрито `test_route_order.py`.
- **Адмінка** (36 роутів, 13 шаблонів) — найбільший ручний шматок; покрита лише `test_admin_chat`/`test_admin_prompts` -> додати smoke-GET на кожну сторінку.
- **PII-regex:** 10-значне число може бути трек-номером/ІПН -> хибні спрацювання; тест на `MGRMY…`. Маска може сховати від моделі телефон, який треба tool'у (зараз жоден tool такого не приймає — задокументувати).
- **Ін'єкції:** regex не повний захист; реальна межа наслідків — confirm-gate side-effect інструментів у `tool_layer`.
- **Jobs:** `BackgroundTasks` губить running-jobs при рестарті (явно описати в README).
- **Latency:** run синхронний (до `REQUEST_TIMEOUT_S`=120), threadpool Starlette = 40 потоків за замовчуванням — під навантаженням насичення; задокументувати/винести в конфіг.
- **`mcp<2` vs fastapi/starlette** у одному lock — перевірити на кроці 1.
- Артефакти `evals/results/*` і `.env` не комітити.

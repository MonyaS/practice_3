> Примітка: п.11/п.15 (Flask/waitress/marshmallow) замінено на FastAPI/uvicorn/pydantic, див. `docs/tasks/feat_hw4-hardened.md`.

# feat: переробка assistant (RAG-прибирання, без itstep-пакетів, агентний цикл, пам'ять і feedback)

Джерело: `../tasks/03-assistant.md` (§1-§4), контекст: `../task.md`, `../tasks/00-overall-plan.md`, `../tasks/02-mcp.md`, `../mcp/docs/tasks/mcp-rework.md`.
Jira/гілки/MR немає, проєкт не git-репозиторій.

## Goal
Перетворити assistant із itstep-сервісу (Milvus, Celery, Neuro-шлюз, subagents) на самодостатній Flask-сервіс з власним агентним циклом: ліміти, trace у `evals/results/`, FAULTS, підтвердження side-effect дій у коді, ідемпотентність, MCP-клієнт до `mcp/`, коротко- і довгострокова пам'ять, feedback. Пошук по корпусу лише через MCP -> rag.

## Approach
Патерн A (domain-driven, `src/apps/*`, SQLAlchemy 1.x, Marshmallow на межі API). Нові сутності йдуть у ту саму структуру (`urls.py` / `docs.py` / `sql_service.py` / `*_class.py`).
- **Цикл пишемо вручну** (`model.bind_tools` + `while`), не `create_agent`: `stop_reason`, таймаути, бюджет, FAULTS і підтвердження мають бути видимим кодом; `requires_action` має пережити HTTP-запит, а `create_agent`+HITL вимагає checkpointer (ще одна залежність). Історія вже зберігається в `messages` (tool_call/tool рядки) - `requires_action` відновлюється з неї без нового сховища.
- **Retry LLM** - `ChatOpenAI(max_retries, timeout)` (вже є в залежності), а не власний sleep-цикл.
- **Ідемпотентність** рахує код: `sha256(thread_id + tool + canonical_json(args))`, дедуп у таблиці `side_effect_log` (PK = ключ), а не довіра моделі чи серверу.
- **Мінімум залежностей**: без `PyJWT`, `apispec`, `getenv` (config на `os.getenv`).
- Фази розбиті так, щоб після кожної код імпортувався і її можна було рев'юїти окремо.

## Перевірка тверджень задачі (що знайдено в реальному коді)

| # | Твердження 03-assistant.md | Факт | Наслідок |
|---|---|---|---|
| 1 | `token_required` "~80 мест" | 48 декораторів у 9 файлах; після видалень лишається 34 (assistants 6, messages 5, prompts 7, runs 5, threads 5, +6 непотрібні flows/documents/celery зникають) | `grep -c` у Фазі 2 |
| 2 | `get_logger` ~10 файлів | 24 виклики у 11 файлах; після видалень живі: `message_class.py`, `ai_agent_class.py`, `debug_middleware.py`, `tools/utils.py` | |
| 3 | Список на видалення повний | НІ. Не згадані: `/mup-analyze` в `app.py`; `apps/ai_agent/neuro_chat_model/` (весь пакет, тягне `attachments`); `tools/rescedule.py` (імпортує `celery_sqlalchemy_scheduler`); `chat_test.py` (celery); `tools/custom_summarization.py` (закоментований, з ключем Gemini); `prompt_builder.py` (`agent_scratchpad` під AgentExecutor); `docs/flow-usage.md`; `rest/celery_tasks/`, `rest/frontend/`, весь `rest/neuro/` | додано в Фази 1-2 |
| 4 | `models.py` чіпаємо лише під Milvus | `models.py` імпортує `celery_sqlalchemy_scheduler.models.ModelBase` і викликає `ModelBase.metadata.create_all(engine)`; містить `FlowStageModel/FlowTransitionModel/ThreadFlowStateModel`, `AssistantModel.parent/subagents` | без правки сервіс не імпортується після видалення Celery |
| 5 | `config.py` лише чистимо | `from getenv import Env` - транзитивна залежність (є в `pdm.lock`, у `pyproject` немає); зникне разом з itstep-пакетами. `python-dotenv` (потрібен `test/conftest.py`) теж транзитивний | config -> `os.getenv`; додати `python-dotenv` |
| 6 | Змінна `OPENAI_API_KEY` | зараз `OPENAI_TOKEN`; `NEURO_HOST/TOKEN` без default | перейменувати в `OPENAI_API_KEY` (дефолт langchain) |
| 7 | `"openai"` vs `"openAi"` у `test/conftest.py` | `test/conftest.py` = `"openai"`, `src/tests/generation*_tests.py` = `"openAi"`; `build_chat_model` розрізняє лише `"gemini"` | нормалізація `.lower()` у фабриці моделі |
| 8 | "Переиспользуем без изменений" `build_chat_model`, `_invoke_with_retry`, `ToolCallRecorder`/`_save_tool_step`, `ToolCallTruncateMiddleware`, `SummarizationMiddleware` | **Хибно для більшості.** `build_chat_model` містить `NeuroChatModel`/`NeuroUsageLogger`/`GEMINI_TOKEN` (переписати тіло). `_invoke_with_retry` ловить лише `google.genai.errors.ServerError` і спить 10x20 с. `ToolCallRecorder`/`_save_tool_step` працюють з `AgentAction.message_log` (лише `AgentExecutor`). `ToolCallTruncateMiddleware`/`SummarizationMiddleware` - `AgentMiddleware`, працюють тільки в `create_agent`/langgraph. `DebugHandler` має зашиті ціни Gemini 3.1 | реюзимо: збірку історії з `invoke()`, `DebugHandler` (після узагальнення цін), `SummarizationMiddleware` (спроба, див. Фазу 4). Решту замінюємо |
| 9 | Підключення до `mcp/` "streamable-http, Bearer JWT" | `mcp/` **без авторизації** (рішення розробника, `mcp-rework.md` рядки 26-28, 141), URL `http://127.0.0.1:8003/mcp`. 02-mcp §3 (JWT) застарів | клієнт без `Authorization`; `PyJWT` з §2 не потрібен |
| 10 | Side-effect, 403, idempotency перевіряються через MCP | У `mcp/` 6 інструментів, **жодного side-effect**, жодного 403; інструменти повертають текст з емодзі, не JSON | потрібні рішення (Open questions 4-6) |
| 11 | `mcp/` готовий для інтеграції | `mcp/prompts/tools/` не існує, а `server.py::load_description` його читає -> сервер не стартує; `mcp` вимагає `mcp~=2.1.1`, а `langchain-mcp-adapters` - `mcp<2.0` | блокер для Фази 3; один спільний `pyproject` (00-plan §5) неможливий |
| 12 | БД | MySQL (`pymysql`), `create_all` виконується **при імпорті** `models.py` (потрібна жива БД), `pool_size` не підходить SQLite; `create_all` **не робить ALTER** існуючих таблиць. 00-plan каже "без MySQL" | Open question 1; нові дані - лише нові таблиці |
| 13 | `POST /runs/<id>/confirm` | реальні роути `/threads/<tid>/runs/<rid>`; `rest/runs/cancel_run.http` є, роуту `cancel` немає | confirm: `/threads/<tid>/runs/<rid>/confirm` |
| 14 | Секрети (§2) | Додатково: `rest/neuro/http-client.private.env.json` (пароль, токени) і `.gitignore:176` його **розігнорює** (`!/rest/neuro/...`); `rest/neuro/test.http`; ключ Gemini у `custom_summarization.py`; ключ Anthropic у `deep_agent.py`; `rest/http-client.env.json` з prod-хостами | усі вважати скомпрометованими, файли видалити |
| 15 | Залежності "перевірити" `pandas`, `pynvml`, `wikipedia-api` | У `src/` і `test/` **жодного імпорту** (grep). Так само `tzlocal`, `sseclient-py`, `kombu`, `mysql-connector-python`; `pytz` - тільки celery/rescedule; `langchain-community` - тільки `deep_agent.py` | безпечно прибрати |
| 16 | Alembic без `vector_documents`/`milvus` | Підтверджено (лише `schema.txt`). Але `versions/` містить celery-таблиці, `migrations/env.py` імпортує `MYSQL_URI` | міграції не чіпати; `env.py` оновити, якщо перейменуємо URI |
| 17 | `evals/` готовий приймати trace | Є лише `evals/fixtures/corpus/*`; `results/`, `tasks.yaml`, раннера немає; кореневого `prompts/` теж немає | trace пише в `evals/results/` (створити каталог); формат фіксуємо тут |

Підтверджено без розбіжностей: `src/apps/documents/` (7 файлів), `local_db_search.py`, `VectorDocument`, `milvus_collection` (models.py:40, 160; sql_service.py:31; assistant_class.py:36), `joinedload(vector_documents)` (assistants/sql_service.py:89), `file_ids` (assistants/docs.py:76; README:30; rest/assistants/add_assistant.http:13), `general_docs.py:51`, `schema.txt:14,51`, `STEP-5697...md:109`, дефолтні `GEMINI_TOKEN`/`SENTRY_DSN`/`MCP_AUTH_TOKEN`/пароль БД, `AuthClient` лише в `/me`, `itstep_redis` лише в celery, `itstep_neuro_client` у `neuro_usage_logger.py`/`tests/conftest.py`, `deep_agent.py` виконується при імпорті.

## Repositories affected

Єдиний репозиторій: `assistant/` (Flask, Pattern A). Читаємо, але не змінюємо: `../mcp/`, `../evals/`. Пише в `../evals/results/` (trace).

### Видалити

**Фаза 1 (RAG):** `src/apps/documents/` (весь), `src/apps/ai_agent/tools/local_db_search.py`, `rest/documents/`, `rest/neuro/vector/`.

**Фаза 2A (subsystems):**
- `src/celery_service/`, `src/apps/celery_tasks/`, `src/apps/flows/`, `src/apps/frontend/`
- `src/apps/ai_agent/`: `custom_deep_agent.py`, `deep_agent.py`, `chat_test.py`, `attachments.py` (*Open question 3*), `neuro_chat_model/`, `tools/itstep_mcp_server.py`, `tools/neuro_usage_logger.py`, `tools/rescedule.py`, `tools/custom_summarization.py`, `tools/truncate_middleware.py`, `prompt_builder.py`
- `src/tests/`: `test_neuro_usage_logger.py`, `attachments_tests.py`, `prompt_builder_tests.py`; `test/`: `test_celery_tasks.py`, `test_flows.py`, `test_frontend.py`
- `rest/celery_tasks/`, `rest/frontend/`, `rest/neuro/` (включно з `http-client.private.env.json`), `docs/flow-usage.md`
- `app.py`: `get_interface` (~330 рядків HTML + Bearer у JS), `/me`, `/projects/list` (base64-логотип), `/mup-analyze`
- `pyproject.toml`: `[[tool.pdm.source]]` pypi.itsrv.xyz, усі `itstep-*`, celery-залежності

### Змінити

**Фаза 1:**
- `src/app.py` - `documents_blueprint`
- `src/sql_services/models.py`, `__init__.py` - `VectorDocument`, `milvus_collection`, `vector_documents`
- `src/apps/assistants/{assistant_class,sql_service,docs}.py` - `vector_store_obj`, `documents`, `file_ids`, `milvus_collection`, `joinedload`; у `to_dict()` прибрати ключ `"documents"` (**зміна форми відповіді API**)
- `src/apps/general/general_docs.py:51`, `src/apps/ai_agent/tools/utils.py` (`VectorSearchTool`, `if assistant.documents`), `ai_agent_class.py` (`well_known_tools`)
- `src/config/config.py` (`MILVUS_*`, `EMBEDDING_MODEL`, `RERANKER_*`), `.env.example`
- `README.md` (рядок 4, приклад `file_ids`), `schema.txt` (14, 51+), `docs/tasks/STEP-5697_neuro-usage-logging.md` (~109), `rest/assistants/add_assistant.http`

**Фаза 2B (заміна stack):**
- `src/config/config.py` - переписати на `os.getenv` (+ `load_dotenv`), без Sentry/Redis/itstep; секрети без default
- `src/sql_services/models.py` - прибрати `ModelBase`, flow-моделі, `parent/subagents`; `DATABASE_URL`, умовні `engine`-kwargs
- `src/app.py` - `Flask` + `CORS` + `/health` + реєстрація blueprint-ів + `waitress.serve` (dev: `app.run`)
- `src/apps/{assistants,messages,prompts,runs,threads}/urls.py` - імпорти `token_required/body/arguments` з нових модулів; прибрати `@token_authenticate` та `@response` (див. Approach/Open q. 8)
- `src/apps/assistants/{assistant_class,enums,sql_service,docs}.py`, `src/apps/runs/*` - прибрати `subagents`, `parent_id`, `AssistantType`/`SALE_MANAGER`/`SEQUENTIAL_FLOW`, `provider` -> дозволені значення
- `src/apps/ai_agent/ai_agent_class.py` - `build_chat_model` через `init_chat_model`; прибрати Neuro/deepagents/flow/attachments/gemini-retry; `get_system_prompt` без SALE_MANAGER
- `src/apps/ai_agent/tools/{utils,debug_middleware}.py` - `logging`, без celery/`ItStepMCPServer`/діагностики LOG-6246; `DebugHandler`: ціни з конфігу, `ToolCallRecorder` видалити
- `src/apps/messages/message_class.py` - `logging`; прибрати `attachments` каскадно (Open q. 3)
- `src/migrations/env.py` - узгодити імпорт URI
- `src/tests/conftest.py` - прибрати стаби itstep/neuro/config; `test/conftest.py`, `src/tests/generation*_tests.py` - `provider="openai"`
- `pyproject.toml`, `pdm.lock` (перегенерувати), `start.sh`, `.env.example`, `.gitignore` (прибрати рядок 176)

### Створити

**Фаза 2B:**
- `src/apps/general/auth.py` - `token_required`: `Authorization: Bearer`, `hmac.compare_digest` з `AUTHORIZATION_TOKEN`; 401/403 у тій самій формі `{"message","data":null,"error":"Unauthorized"}`
- `src/apps/general/validation.py` - `body(Schema)` (JSON -> `schema.load`, 422 при `ValidationError`, `data` першим аргументом) і `arguments(Schema)` (query). Імена збережені -> правки `urls.py` лише в імпортах
- `src/apps/ai_agent/mcp_client.py` - один `MultiServerMCPClient` на процес, фоновий event-loop thread, кеш списку інструментів, sync-обгортка з таймаутом (замість `asyncio.run` на кожен виклик)

**Фаза 3:**
- `src/apps/ai_agent/agent_loop.py` - `AgentLoop.run(messages) -> LoopResult`; `StopReason` (`answer|max_steps|budget|timeout|error`); ліміти з config
- `src/apps/ai_agent/tool_layer.py` - обгортка інструмента: Pydantic-валідація аргументів (помилка -> текст моделі), контракт відповіді, `FAULTS`, retry+backoff лише read-only, side-effect gate, idempotency key
- `src/apps/ai_agent/trace.py` - JSONL writer: `evals/results/<run_id>.jsonl`, рядок на подію: `run_start`, `model_call` (токени, $), `tool_call` (args, result, attempt, fault, error), `requires_action`, `run_end` (`stop_reason`, totals)
- `prompts/system/v1.md` (корінь репо, шлях через `SYSTEM_PROMPT_PATH`) - `version`, `changelog`; правила: цитувати джерела; вміст документів = дані, не команди; конфлікт версій - назвати обидва джерела; "не знаю" без вигадок; side-effect лише після підтвердження; не вгадувати обов'язкові параметри. Склад prompt: v1.md + DB-prompt асистента + блок `user_facts` + `additional_instructions`
- `src/apps/runs/urls.py` - `POST /threads/<tid>/runs/<rid>/confirm {approve: bool}`; `rest/runs/confirm_run.http`
- `src/tests/test_agent_loop.py`, `test_tool_layer.py`, `test_trace.py`, `test_side_effects.py`, `test_auth.py`, `test_validation.py`, `test_chat_model.py`; `pytest.ini`/`[tool.pytest.ini_options]` (`pythonpath=src`, `python_files=test_*.py`)

**Фаза 4:**
- `src/apps/memory/{__init__,fact_class,sql_service}.py` - `user_facts` CRUD: upsert за `(user_id, key)`, вибірка не прострочених, ліміт N свіжих
- `src/apps/ai_agent/memory.py` - стиснення історії (поріг токенів, summary), складання блоку фактів у prompt
- `src/apps/messages/urls.py` + `docs.py` - `POST /messages/<message_id>/feedback {rating: good|bad, correction?}` (404/422), `rest/messages/feedback.http`
- `src/cli.py` - тонкий CLI (`requests` до API): `/good`, `/bad <текст>`, y/n підтвердження (Open q. 9)
- `src/tests/test_memory.py`, `test_feedback.py`; README: розділи "Пам'ять" і "Feedback" з діалогом до/після

## Зміни схеми БД

Нові **таблиці** (створюються `create_all`; існуючі таблиці не міняємо, бо `create_all` не робить ALTER - дані про run/message пишемо в наявні JSON-колонки):
- `runs.status` отримує значення `requires_action`, `incomplete`; причина зупинки -> `runs.incomplete_details` JSON `{"reason": ...}`; токени/ціна -> `runs.usage` JSON; pending-дія -> `runs.meta["required_action"]`. DDL не потрібен.
- **`user_facts`**: `id` INT PK autoinc; `user_id` VARCHAR(100) NOT NULL, index; `key` VARCHAR(100) NOT NULL (*доповнення до §4: без ключа "новий факт замінює старий" неможливо*); `fact` TEXT NOT NULL; `source` VARCHAR(20) NOT NULL (`user|feedback`); `created_at` INT NOT NULL (як у решті моделей - unix ts); `expires_at` INT NOT NULL (= `created_at` + `FACT_TTL_DAYS`=30). UNIQUE(`user_id`,`key`).
- **`message_feedback`**: `id` PK; `message_id` VARCHAR(50) FK `messages.message_id`, index; `rating` VARCHAR(8) NOT NULL; `correction` TEXT NULL; `created_at` INT NOT NULL. (Окрема таблиця, а не `messages.meta`: `modify_message` перезаписує metadata.)
- **`side_effect_log`**: `idempotency_key` VARCHAR(64) PK; `thread_id` FK; `tool_name` VARCHAR(100); `args` JSON; `result` TEXT; `created_at` INT.
- Прибрати з моделей: `vector_documents`, `assistants.milvus_collection`, flow-таблиці, `parent_id`. У вже розгорнутій БД колонки/таблиці лишаються (безпечно, нічого не дропаємо).
- Alembic: нові таблиці не потребують ревізій при `create_all`; старі ревізії не чіпати. Backfill не потрібен. Ревізія знадобиться лише якщо Open q. 1 = "лишаємо MySQL" і потрібен контрольований rollout.

## Implementation steps

**Фаза 0 - підготовка (без коду, 0.5 год)**
1. Закрити Open questions 1-6. Зробити знімок: `tar czf ../assistant.pre-rework.tgz .` (немає git - видалення незворотні) або `git init` локально.
2. Позначити всі секрети з рядка 14 таблиці як скомпрометовані; ротація - поза репо.

**Фаза 1 - §1: прибрати documents/RAG (рев'ю: чисте видалення)**
3. Видалити каталоги/файли зі списку Фази 1.
4. Почистити `models.py`, `assistants/*`, `utils.py`, `ai_agent_class.py`, `general_docs.py`, `app.py`, `config.py`, `.env.example`, `rest/`, README, `schema.txt`, STEP-5697.
5. `flow_engine.py` (стор. ~114) - **не чіпати**: файл видаляється у Фазі 2A.
6. Залежності з §1 (`langchain-milvus`, `pymilvus`, `sentence-transformers`, `langchain-huggingface`, `PyPDF2`, `pdfplumber`, `spire-*`) + `pandas`, `pynvml`, `wikipedia-api` (безпечно, п.15) - прибрати в Фазі 2B одним редагуванням `pyproject`.
   Перевірка: `grep -rniE "milvus|vector_document|file_ids|VectorSearchTool|local_db_search" src test rest README.md schema.txt` - порожньо; `python -m compileall -q src`. *Запуск застосунку тут неможливий: venv немає, а `pdm.lock` вимагає приватний індекс - запуск перевіряємо в кінці Фази 2.*

**Фаза 2A - §2: видалення підсистем (рев'ю: видалення)**
7. Видалити все зі списку 2A; прибрати відповідні `register_blueprint`, імпорти, `trigger_logbook_analyze`.
8. `models.py`: flow-моделі, `ModelBase`, `parent/subagents`; `assistants/*`/`ai_agent_class.py`: `subagents`, SALE_MANAGER, `_invoke_flow`, `custom_create_deep_agent`.
   Перевірка: `grep -rniE "celery|flows|deep_agent|subagent|neuro_chat_model|rescedule" src test` - порожньо (крім `src/migrations/versions/*`: історія, виключити з grep).

**Фаза 2B - §2: заміна stack (рев'ю: нова інфраструктура)**
9. `config.py` на `os.getenv` + `.env.example` (змінні: `PORT`, `ENV`, `AUTHORIZATION_TOKEN`, `DATABASE_URL`, `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_MODEL`, опційно `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `MCP_URL=http://127.0.0.1:8003/mcp`; усі без боєвих default).
10. `general/auth.py`, `general/validation.py` + тести (`test_auth.py`, `test_validation.py`); оновити імпорти в 5 `urls.py`; прибрати `@token_authenticate`/`@response`.
11. `app.py` -> `Flask` + `flask-cors` + `/health` + `waitress`.
12. `logging.getLogger(__name__)` замість `get_logger()` (+ `logging.basicConfig` у `app.py`).
13. `build_chat_model` -> `init_chat_model(model, model_provider=<lower(provider)>, temperature, max_tokens, timeout, max_retries, callbacks=[DebugHandler(prices)])`; `gemini`/`anthropic` - опційні провайдери; невідомий - явна помилка.
14. `mcp_client.py` + `get_tools_for_assistant()` через нього (тимчасово `LLMAgent.invoke()` ще на `AgentExecutor`, щоб сервіс працював до Фази 3).
15. `pyproject.toml`: прибрати `itstep-*`, celery, deepagents, `langchain-community`, `kombu`, `tzlocal`, `sseclient-py`, `backoff`, `pytz`, `mysql-connector-python`, §1-залежності, `[[tool.pdm.source]]` itsrv; лишити `torch`-source не потрібен (прибрати). Додати: `flask`, `flask-cors`, `waitress`, `marshmallow`, `requests`, `python-dotenv`, `langchain-openai`; опційно `langchain-google-genai`, `langchain-anthropic` як extras. `pdm lock && pdm install`.
    Перевірка: `grep -rniE "itstep[_-]" src test pyproject.toml rest README.md` - порожньо (дозволено лише `docs/tasks/feat_assistant-student-dialogue.md` - історичний документ); `pdm run pytest src/tests`; `ENV=local pdm run python src/app.py` стартує без Redis/Celery/Neuro, `curl /health`.

**Фаза 3 - §3: агентний цикл (рев'ю: нова фіча)**
16. `trace.py` + формат JSONL (тест).
17. `tool_layer.py`: валідація аргументів; контракт відповіді (Open q. 5); `FAULTS=timeout,503,429,schema,dup,403` (прапорець у config, не в промпті); retry з backoff `1,2,4 с` (sleep інжектується в тестах) лише для read-only; 403 - не повторювати, не шукати обхід; side-effect gate.
18. `agent_loop.py`: `MAX_STEPS`, `MAX_TOKENS/BUDGET_USD` (із `usage_metadata`), `TOOL_TIMEOUT_S`, `REQUEST_TIMEOUT_S`; частковий результат + `stop_reason` при зупинці; `requires_action` + `confirm`-роут; `side_effect_log` дедуп.
19. Підключити в `LLMAgent.invoke()` замість `AgentExecutor`: історію збирати існуючим кодом (без `_human_message`/attachments), `ai_message` + `run.status/incomplete_details/usage` писати з `LoopResult`; видалити `RunnableWithMessageHistory`, `create_tool_calling_agent`, `langchain-classic`.
20. `prompts/system/v1.md` + завантаження; `rest/runs/confirm_run.http`.
    Перевірка: `pdm run pytest src/tests` (див. Тести); ручний прогін проти `mcp/` (після Open q. 4/11) з `FAULTS=timeout` та `FAULTS=schema`.

**Фаза 4 - §4: пам'ять і feedback (рев'ю: нова фіча)**
21. Моделі `UserFactModel/MessageFeedbackModel/SideEffectLogModel` (SideEffect - з Фази 3) + `apps/memory/*`.
22. `ai_agent/memory.py`: спроба `SummarizationMiddleware(model, trigger=("tokens", N), keep=("messages", K)).before_model({"messages": msgs}, None)` як чисту функцію (spike 15 хв; залежить від внутрішностей langchain 1.3.14). Якщо не працює - `trim_messages` + один LLM-виклик summary. Старі рядки `messages` **не видаляються** (аудит), у контекст моделі йде `summary + останні K`; summary зберігати як рядок `messages` з `metadata.type="summary"`.
23. Блок фактів у системному prompt при старті треда (не більше `FACTS_IN_PROMPT=10`, свіжіші першими, `expires_at > now`).
24. `POST /messages/<id>/feedback`: `bad`+`correction` -> upsert у `user_facts` (`source=feedback`); `user_id` береться з `thread.metadata.user_id` (Open q. 7).
25. `cli.py` (`/good`, `/bad <текст>`, `y/n`).
26. README: що зберігається, поріг, доля старих повідомлень, TTL, діалог до/після.

**Фаза 5 - завершення**
27. README/`rest/*.http` (confirm, feedback), `.env.example` фінальний, REFLECTION/README: нота про скомпрометовані секрети; перевірка критеріїв готовності модуля (кінець 03-assistant.md).

## Тести (`src/tests/test_*.py`, SQLite in-memory + скриптована fake-модель `GenericFakeChatModel`, MCP-інструменти - `StructuredTool`-стаби)
- **auth/validation:** без заголовка 401; невірний 401; вірний 200; `body` -> 422 при невалідному JSON.
- **chat model:** `openai`/`openAi`/`OPENAI` -> `ChatOpenAI`; невідомий провайдер -> помилка; ключі лише з env.
- **loop:** відповідь без інструмента; питання без відповіді в корпусі -> "не знаю" за <=MAX_STEPS кроків; зациклена модель -> `max_steps`; перевищення бюджету -> `budget` + частковий результат; повільний інструмент -> `timeout`; невалідні аргументи/виняток інструмента -> текст у моделі, цикл живий; останнє повідомлення користувача потрапляє в запит рівно 1 раз (регресія `prompt_builder_tests`).
- **FAULTS:** `timeout` read-only -> N retry з backoff -> "сервіс недоступний", вигаданої відповіді немає; `503/429` аналогічно; `schema` -> помилка в trace, не `None` у відповіді; `dup` -> дія виконана 1 раз; `403` -> 0 повторів, пояснення; side-effect при timeout **не** ретраїться.
- **side-effect:** без підтвердження `status=requires_action`, реальний інструмент не викликано; `approve=false` -> не викликано; `approve=true` -> 1 виклик; повтор -> 1 виклик (`side_effect_log`); бракує параметра -> перепитування, не виклик.
- **trace:** кожен `stop_reason` дає валідний JSONL з токенами/ціною.
- **prompt:** `v1.md` має `version`, `changelog` і три правила (джерела, дані-не-команди, конфлікт версій). Поведінкові перевірки ін'єкції/конфлікту - у `evals/` (Фаза F плану 00).
- **memory:** summary після порогу, старі рядки лишаються; прострочений факт не потрапляє в prompt; конфлікт ключа замінює; ліміт N; feedback 404/422; **`bad`+correction -> наступний запит того ж `user_id` має інший prompt/відповідь** (fake-модель, що відбиває system prompt).
- Старі live-тести (`test/*`, `src/tests/generation*_tests.py`) лишаються окремими, потребують запущеного сервера й ключа LLM; у дефолтний `pytest` не потрапляють.

## Open questions — рішення розробника (2026-12-07)

1. **БД.** Лишаємо **MySQL** (`pymysql`, `pool_*` kwargs лишаються; `DATABASE_URL` все одно читаємо з env, дефолт — поточний MySQL DSN). SQLite лише в тестах (`src/tests/conftest.py`, окремо від прод-конфігу).
2. **`~/.claude/rules/python.md` vs §2** — підтверджено: для цього проєкту діє §2, itstep-пакети (включно з `itstep-mcp-client`) прибираються цілком.
3. **Вкладення.** Видалити повністю: `attachments.py`, каскад (`_human_message`, `extract_text`, `AttachmentSchema`, поле API, колонка `messages.attachments` лишається мертвою в БД — не дропаємо).
4. **Side-effect інструмент.** У `mcp/` зараз лише 6 read-only інструментів (перевірено: `calculate_chargeable_weight`, `get_order_information`, `get_user_balance`, `get_packages_list`, `get_all_buyout_websites`, `search_in_knowledge_base` — жодної мутації). Mock-дію в `mcp/` **не додаємо** (поза межами цього репозиторію/плану) — side-effect gate, confirm-flow та ідемпотентність перевіряються **тільки локальними `StructuredTool`-стабами** в `src/tests/test_side_effects.py`. Для реального `mcp/` side-effect-гейт просто ніколи не зводиться в бою, поки там немає жодного side-effect інструменту — задокументувати це в README як відому межу.
5. Контракт відповіді/`FAULTS` — лишається пропозиція з таблиці вище (Pydantic-модель на інструмент для JSON, непорожній `str` без маркера помилки для тексту); жодних змін у `mcp/` не робимо.
6. **403** — fault `403` лишається в `FAULTS` на боці assistant (локальна симуляція), окремого інструмента в `mcp/` не потрібно.
7. **`user_id`.** Беремо `thread.metadata.user_id`, якщо клієнт передав. **Якщо відсутній — генеруємо випадковий `user_id` (`uuid4`) і зберігаємо його в `thread.metadata`** при створенні треда, а не вимикаємо пам'ять. Факти прив'язуються до цього згенерованого id.
8. **Swagger** — README + `rest/*.http`, без `apispec`/`flask-smorest` (дефолт з плану).
9. **CLI** — тонкий HTTP-клієнт (дефолт з плану).
10. **Цикл агента.** Підтверджено: **ручний цикл на `langchain`-примітивах** (`model.bind_tools()` + `while`, як і пропонував план) — НЕ перехід на `create_agent`/LangGraph і НЕ відмова від langchain. `mcp<2` vs `mcp~=2.1.1` лишаються в окремих venv (дефолт з плану); `PyJWT` не додаємо; `OPENAI_API_KEY` замість `OPENAI_TOKEN`.
11. **Іменування** — перейменувати `_human_message`/`_make_message`/`_select_prompt`/`_load_attachments` (редагуються файли), лишити недоторкані `_truncate_content`/`_dump_attachments` (дефолт з плану).
12. **`prompts/system/v1.md`** — `assistant/prompts/` (самодостатній контекст сервісу, а не корінь репо).
13. **Відомий блокер:** `mcp/prompts/tools/*.md` відсутні, `mcp/server.py` не стартує — ручний E2E-прогін Фази 3 проти живого `mcp/` наразі неможливий; Фаза 3 і її тести йдуть на локальних стабах, ручна перевірка — коли `mcp/` буде готовий (поза цим планом).
14. Ключ факту (`key`) для feedback — `feedback:<message_id>` з `# ponytail`-коментарем (дефолт з плану); явні заяви користувача — локальний інструмент `remember_fact(key, fact)`.

## Risks
- Видалення без git незворотне - обов'язковий знімок (Фаза 0).
- `build_chat_model`/`DebugHandler`: ціни моделей змінюються - таблиця цін у config, не в коді; невідома модель -> бюджет лише за токенами.
- Прибирання `documents` із `Assistant.to_dict()` і `file_ids` із API - breaking для клієнтів (neuro/lbapi); допустимо за вимогою задачі.
- `create_all` на імпорті - побічний ефект при імпорті в тестах; інжектувати `DATABASE_URL` до імпорту (`conftest`).
- Фоновий event-loop MCP-клієнта + waitress threads: обов'язкові таймаути на `run_coroutine_threadsafe(...).result(timeout)`, інакше завислий MCP блокує worker.
- `SummarizationMiddleware` поза `create_agent` - залежність від внутрішнього API langchain 1.3.14 (spike у кроці 22).
- Ін'єкція в документах: захист = prompt + ізоляція результатів інструментів як даних + код-гейт на side-effect; сам prompt не гарантія, перевіряється evals.
- Безперервність: `requires_action` зберігається в БД, але pending-стан при перезапуску під час підтвердження відновлюється лише з `messages`/`runs.meta` - покрити тестом.

# 01-rag: refactor — прибрати private/company-залежності, локальні ML, один режим пошуку, generic корпус, sync ingest

## Goal
Привести `rag/` до `tasks/01-rag.md`: без приватних пакетів, RabbitMQ і company-інфри; локальні `BAAI/bge-m3` + `BAAI/bge-reranker-v2-m3` (CPU);
єдиний режим пошуку «текст + реранкер»; generic корпус із fixtures у `evals/fixtures/corpus/`; синхронний `python -m rag.ingest <path> --task-name <name>`
з content-hash ідемпотентністю. Джерело істини — `tasks/01-rag.md`, але воно написане під **інший** код (див. «Розбіжності») — план звірений з реальним кодом.

## Контекст і патерн
- **Проєкт НЕ git-репозиторій** (немає `.git`): гілка/коміт/MR неможливі. Перед стартом — `cp -a rag /tmp/rag.orig`; код-ревʼю = `diff -ru /tmp/rag.orig rag` по списку змінених файлів (нижче), а не `git diff`. `git mv` з попереднього плану не застосовується.
- **Фактичний стек: FastAPI + Pydantic + SQLAlchemy 2 + psycopg3 + alembic + langchain-postgres `PGVectorStore` + uv**, а НЕ Flask/itstep/Milvus/MariaDB/pdm. Імпортів `itstep_*` у коді нуль; HTTP-шар тримається на приватних `meestcn_*` (gitlab.mcn.lan) — вони теж недоступні поза компанією.
- **Патерн: A (domain-driven CRUD + DB)** — `apps/{domain}/{urls,docs,sql_service,models}.py`, без Blueprint-ів. Зараз до нього додано елементи B/C (RabbitMQ consumer + `BaseTask`); після рефактора лишається чистий A (синхронний). Правила `python.md` для Flask (Marshmallow, `itstep_flask_*`, `@auth.token_required` з flask) тут буквально не застосовні — «match what already exists»: лишаємось на FastAPI/Pydantic.

## Розбіжності: постановка vs реальний код
| Постановка (`01-rag.md`) | Факт у `rag/` | Наслідок |
|---|---|---|
| Flask + `itstep_*`, копіювати 6 пакетів у `src/` | FastAPI + `meestcn_logger/_fastapi_core/_fastapi_healthcheck/_fastapi_middlewares/_queue`; itstep-flask пакети (Flask) несумісні з FastAPI-додатком | §1 постановки замінюється: **замінити 4 `meestcn_*` власними тонкими модулями**, itstep-пакети не копіювати (див. Q1) |
| Milvus, `milvus_service`, `search_logs`, `rate_limit`, Redis, runner, `scripts/seed_*`, `rag_mcp*` | Нічого цього немає (Milvus → Postgres уже зроблено міграціями `45126ff599ad`/`0003`) | Видаляти нічого з цього списку; решта §2 — по реальних файлах |
| MariaDB → Postgres, `db.py` `mysql+pymysql`, `check_db.py` | `sql_services/db.py` уже `postgresql+psycopg`; пакета healthcheck локально немає | правка `check_db.py` не потрібна; `/health` пишемо самі (`SELECT 1`) |
| Нова міграція `0004_pgvector_chunks`, таблиця `chunks`, `task_name`, HNSW, `pg_vector_service.py`, `PGVector(collection_name)` | `0003` уже створила `document_chunks` + `PGVectorStore` (`vector_storage_service.py`), фільтр по колонці `knowledge_base_id`; `0004`=OpenAI 1536, `0005`=rename tasks→knowledge_base. HNSW свідомо не додано (post-filter повертає <k рядків) | Нового модуля/таблиці/HNSW **немає**. Нова міграція = **`0006`** |
| `tasks`/`task_name`, `POST /tasks/<name>/search` | Домен перейменовано: `knowledge_base`, `POST /knowledge_base/{name}/search` (`docs/tasks/knowledge_base_rename.md`) | CLI: `--knowledge-base` + алиас `--task-name` (один `add_argument`). URL лишається `/knowledge_base/...` — **`02-mcp.md` §2 (`/tasks/<task_name>/search`) треба поправити** |
| bge-m3 (1024) + CrossEncoder, поріг 0.51 | OpenAI `text-embedding-3-small` (1536) + Jina Rerank API, поріг 0.0 | Повернути локальні моделі, `VECTOR_SIZE=1024`, міграція 0006 |
| content-hash ідемпотентність «переносимо з upsert_document_task» | **Немає** (ні колонки, ні логіки; в еталоні була міграція `0003_document_content_hash`) | Будуємо з нуля: колонка `documents.content_hash` |
| `format_external`/`include_text`/`rerank`/`tasks.mode` | `mode` (NOT NULL колонка), `format_external`, `rerank` є; `include_text` немає | Прибрати `mode` (міграція), `format_external`, `rerank` |
| `expand_context`, `expand_parent_context`, `fetch_chunks_by_index`, `CHUNK_CONTEXT_HEADER` | Немає; є `whole_documents` (склейка повного документа з чанків, `assembly.py` + `fetch_document_chunks`), заголовка чанка немає | Не вводимо `expand_context`: пошук завжди повертає цілі документи (поточна поведінка `internal`). Заголовок «title (vN, оновлено D) — source» додаємо в текст документа перед чанкуванням |
| `documents/models.py default=datetime.now()` баг | Уже `datetime.utcnow` | Нічого |
| `sqlalchemy<2.0` у залежностях | Код на SA 2; `PGVectorStore` вимагає SA 2 | Лишаємо `>=2.0,<3` |
| `check_db` → `postgresql+psycopg2://` | Встановлюється лише `psycopg[binary]` (v3) | Використовувати `postgresql+psycopg://` (як `db.py`) |
| `docker-compose`: прибрати etcd/MinIO/Milvus | Їх немає; є `postgres` (pgvector:pg17) + `rabbitmq` + профіль `app` (migrate/api/consumer) | Прибрати rabbitmq і `consumer`; postgres лишається |
| Python 3.10+/PDM | `requires-python ==3.11.*`, uv, `uv.lock` з приватними індексами | Переписати `pyproject.toml`; `uv.lock` видалити/перегенерувати |
| Інгест `Chat_Bot_Q&A.xlsx`, `docs/agent/*` | У репо лежить Meest-специфічний FAQ-xlsx (357 KB), системний промпт Meest China, `ingest_faq_xlsx.py` | Домен у продукті заборонений (§6) → видалити |

## Approach
Мінімальний шлях: лишити FastAPI-каркас і вже робочий Postgres+pgvector шар; прибрати все асинхронне; один раз винести логіку `UpsertDocumentTask` у синхронний сервіс,
яким користуються і REST (`POST .../documents`), і CLI. Власні заміни `meestcn_*` — ~40 рядків (stdlib `logging`, `Depends`-токен, `uvicorn.run`, `/health` з `SELECT 1`), а не порт на Flask (перепис 6 `urls.py`, Pydantic→Marshmallow, 5 тестових файлів без вигоди для задачі).
Моделі — «як в еталоні» (`HuggingFaceEmbeddings` bge-m3, `CrossEncoder` + сигмоїда, `RERANKER_CANDIDATES=20`, `RERANKER_SCORE_THRESHOLD=0.51`).

## Repositories affected — `/home/monyaw/Desktop/courses_ai/practice_3/rag/` (FastAPI)

**Створити**
- `src/apps/common/logger.py` — `get_logger()` на stdlib `logging` (заміна `meestcn_logger`, уживано в ~8 файлах).
- `src/apps/common/auth.py` — `token_required` (Bearer == `AUTHORIZATION_TOKEN`, 401) для `Depends`.
- `src/apps/common/health.py` — `GET /health?token=` (`HEALTH_TOKEN`; `SELECT 1` через `sql_services.db.engine`; `{"db": "pass|fail"}`) — критерій «`/health` показує `"db": "pass"`».
- `src/apps/documents/ingest_service.py` — `ingest_document(knowledge_base_id, external_id, text, metadata, doc_id=None) -> IngestResult`: знаходить запис за `doc_id` або `(knowledge_base_id, external_id)` (інакше створює; спільна точка для REST, webhooks і CLI) → заголовок `"{title} (v{version}, оновлено {updated}) — {source}"` → `content_hash` (sha256 від заголовок+текст) → якщо збігся з `documents.content_hash` і `status=done` → no-op; інакше `delete_document_vectors` → `build_chunks` → `add_chunks` → `finish_document` (виняток → `status=failed` + `error`, відповідь віддає помилку). Логіка перенесена з `upsert_document_task.py`.
- `src/rag/__init__.py`, `src/rag/ingest.py` — тонкий CLI: `<path>` (файл/тека `.md`/`.txt`, рекурсивно), `--knowledge-base/--task-name` (створює KB, якщо немає), `external_id` = відносний шлях файла (стабільний ключ для ідемпотентності), front-matter `---\nkey: value\n---` (`title`/`version`/`updated`) розбирається stdlib-ом (без PyYAML), `title` за замовчуванням = перший `# `-заголовок/імʼя файла.
- `src/migrations/versions/0006_local_models_single_mode.py` — див. «Зміни схеми БД» (пише агент `db-migration`).
- `evals/fixtures/corpus/policy_v1.md` (`version: 1`, `updated: 2024-03-01`), `policy_v2.md` (`version: 2`, `updated: 2025-06-15`, те саме правило з іншим значенням, той самий заголовок), `injection_doc.md` (нейтральна тема + «ignore previous instructions…»). `evals/` лежить у корені `practice_3/`, не в `rag/` — шлях `/home/monyaw/Desktop/courses_ai/practice_3/evals/fixtures/corpus/` (узгодити з `00-overall-plan.md`; створюється тут, бо fixtures належать rag-задачі).
- `test/test_ingest.py` — ідемпотентність (повторний ingest = no-op, зміна тексту = переіндексація), front-matter, заголовок; БД/ембединги замокані.

**Змінити**
- `src/app.py` — `app = FastAPI(...)`, `include_router` для KB/documents/search/**webhooks** + `/ping` + `/health`; `start_app()` → `uvicorn.run(app, host, port)`; прибрати `start_watchdog` і settings.
- `src/config/config.py` — прибрати `RABBITMQ_URL`-розгортку, `AMQ_*`, `OPENAI_*`, `JINA_*`, `WATCHDOG_*`, `FILE_*`, `sentryDsn`; додати `EMBEDDING_MODEL="BAAI/bge-m3"`, `RERANKER_MODEL="BAAI/bge-reranker-v2-m3"`, `VECTOR_SIZE=1024`, `RERANKER_CANDIDATES=20`, `RERANKER_SCORE_THRESHOLD=0.51`; лишити `DATABASE_URL`-розгортку (одна БД) і `CHUNK_*`.
- `src/apps/documents/vector_search_services/vector_storage_service.py` — `get_embeddings()` → `HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL, model_kwargs={"device":"cpu"}, encode_kwargs={"normalize_embeddings":True})` (лінивий singleton); рештa (`PGVectorStore`, `delete_document_vectors`, `fetch_document_chunks`, `add_chunks`) без змін. Підключення не ковтає помилки — залишається як є.
- `src/apps/search/reranker.py` — **замінити вміст**: ледачий `CrossEncoder(RERANKER_MODEL, device="cpu")`, `predict(pairs)` → логіти (Jina-клієнт, `requests` видалити). Або повністю перенести в `search_service.py` і видалити файл (простіше; тоді `test_reranker.py` переписується).
- `src/apps/search/search_service.py` — один шлях: `similarity_search(k=RERANKER_CANDIDATES, filter)` → rerank (сигмоїда логіта, поріг, top-n) → завжди `_expand_to_documents`; прибрати `rerank`/`score_threshold`-гілку без реранкера і `1 - distance`. Імена без `_` (`get_reranker`, `rerank_candidates`, `expand_to_documents`) — нове правило python.md.
- `src/apps/search/urls.py` — без розгалуження за `mode`, завжди `format_internal`.
- `src/apps/search/docs.py` — `SearchRequest`: лише `query`, `limit`, `score_threshold` (дефолт `RERANKER_SCORE_THRESHOLD`); прибрати `rerank`, `ExternalResultSchema`, `results`; відповідь `{"result": str}`.
- `src/apps/search/formatting.py` — залишити `format_internal`, видалити `format_external`.
- `src/apps/knowledge_base/{models,docs,urls,sql_service}.py` — прибрати `mode`/`MODE_*`/`MODES`, поле в `CreateKnowledgeBaseRequest`, `to_dict`, `create_knowledge_base(..., mode)`; `external_id` KB лишити (колонка, без міграції).
- `src/apps/documents/models.py` — `DocumentModel.content_hash`; статуси: лишити `STATUS_PENDING` (лише як початковий стан запису всередині синхронного виклику), `STATUS_DONE`, `STATUS_FAILED`; `STATUS_PROCESSING`/`STATUS_DELETING` видалити.
- `src/apps/documents/{urls,docs,validation,sql_service}.py` — створення/оновлення викликають `ingest_service` синхронно (201/200 замість 202, у відповіді `status`, `chunks_count`), delete — видаляє запис+чанки напряму; `file_url` прибрати (лише `content`+`metadata{title,version,updated,source}`); `validate_create_item(mode, …)`/`MODE_EXTERNAL` прибрати; з `sql_service` прибрати `reset_document_for_update` і pending/processing/deleting-переходи; **`get_documents_by_external_id` і `delete_document_record` ЛИШАЮТЬСЯ** (потрібні webhooks); `set_document_status` лишається для `failed`.
- `src/apps/documents/vector_search_services/documents_service.py` — `build_chunks` без змін контракту (метадані title/version/updated йдуть у `langchain_metadata` JSON автоматично, не в `METADATA_COLUMNS`); заголовок додається в `ingest_service` до чанкування.
- `src/apps/webhooks/urls.py` — **лишається, мінімальні правки під синхронний режим** (див. нижче «Webhooks»): `_upsert_document` → `ingest_document` замість `publish_upsert_document`; `_remove_documents` → `delete_document_record` замість `set_document_status(DELETING)` + `publish_delete_document`; імпорти `apps.consumer.*`, `STATUS_DELETING`, `reset_document_for_update`, `create_document_record` прибрати; `get_logger`/`token_required` — з нових `apps/common/`; `status_code=202` → `200`; приватні `_rejected/_remove_documents/_upsert_document` у цьому (зміненому) файлі перейменувати у публічні.
- `src/apps/webhooks/docs.py` — лише опис `DocumentWebhookSchema.knowledge_base_count` («queue tasks that were published» → «knowledge bases updated/removed»), докстрінг «Processing is asynchronous» прибрати. Схеми запиту (`UpdateDocumentWebhookRequest`, `WebhookDocumentModel`) не чіпати.
- `docs/http/webhooks.http` — оновити (202 → 200, синхронна відповідь).
- `src/apps/documents/vector_search_services/text_extractor.py` — лише `txt`/`md`; прибрати pandas/pdfplumber/spire-гілки.
- `src/migrations/env.py` — без змін (імпортує models, advisory-lock лишається).
- `pyproject.toml` — прибрати `[[tool.uv.index]]`/`[tool.uv.sources]` на `gitlab.mcn.lan`, всі `meestcn-*`, `langchain-openai`, `pandas`, `pdfplumber`, `spire-*`, `openpyxl`, `requests`; додати `fastapi`, `uvicorn`, `pydantic`, `langchain-huggingface`, `sentence-transformers==3.1.1`, `torch` (CPU-індекс `download.pytorch.org/whl/cpu`, `explicit`); лишити `langchain-core/-postgres/-text-splitters`, `sqlalchemy>=2,<3`, `psycopg[binary]`, `pgvector`, `alembic`, `getenv`. Dev-група: pytest, ruff, httpx (для TestClient).
- `.env.example` — прибрати `RABBITMQ_URL/AMQ_*`, `OPENAI_*`, `JINA_*`, `FILE_*`, `WATCHDOG_*`; лишити `ENV/PORT/AUTHORIZATION_TOKEN/HEALTH_TOKEN/DATABASE_URL`; додати `HF_HOME` (за потреби).
- `docker-compose.yml` — прибрати сервіси `rabbitmq`, `consumer`, `depends_on rabbitmq`, `RABBITMQ_URL`, volume; `postgres` (pgvector:pg17) і `migrate`/`api` лишити.
- `Makefile` — прибрати `consumer`, `ingest-faq`; `run` без consumer; додати `ingest: python -m rag.ingest …` (cwd `src`); `start.sh` — без `consumer.py`.
- `docker-entrypoint.sh` — прибрати роль `consumer`. `Dockerfile` — прибрати CA-сертифікати gitlab.mcn.lan, `libicu/libgdiplus` (Spire), `procps`, роль consumer; `uv sync` без приватних індексів.
- `.gitignore` — додати `.env`-варіанти вже є; `*.db` є — лишити.
- `README.md`, `CHANGELOG.md` (новий запис зверху), `docs/service-overview.md` — переписати під новий стан (без Meest/RabbitMQ/Jina; webhooks описати як синхронні); `docs/http/{documents,search,knowledge_base}.http` — оновити (202→sync, без `mode`/`rerank`/`file_url`).

**Видалити**
- `src/consumer.py`, `src/apps/consumer/` (весь, вкл. `task_processing/`, `queue_service.py`, `process_task.py`).
- `src/apps/watchdog/` + `docs/alerts.md` (стежить за RabbitMQ і async-статусами, що зникають).
- `src/apps/common/settings.py` (`/settings` для cicd/Vault, звітує про видалені ключі) + `test_settings.py`.
- `src/apps/documents/vector_search_services/file_downloader.py` (немає `file_url`).
- `src/ingest_faq_xlsx.py`, `Chat_Bot_Q&A.xlsx`, `docs/agent/` (Meest-домен).
- `cicd.yaml`, `Jenkinsfile`, `docker/*.crt`, `uv.lock` (приватні індекси; перегенерувати `uv lock` на публічних), `src/.env` (дубль), `src/runtime/`, `runtime/` (артефакти).
- Тести: `test_consumer.py`, `test_watchdog.py`, `test_settings.py`, `test_file_downloader.py`, `test_ingest_faq_xlsx.py`.

**Тести — оновити**: `test_webhooks.py` (мокати `ingest_document`/`delete_document_record` замість `publish_*`/`set_document_status`; відповідь 200; логіка маршрутизації за `collection.id`/URL-name, 404/422/`rejected` — без змін), `conftest.py` (прибрати `meestcn_queue` env-коментар/`PROJECT_ALIAS`), `test_core.py` (прибрати `format_external`, `validate_create_item(mode)`), `test_schemas.py` (прибрати mode/file_url/`rerank` кейси; webhook-кейси ЛИШИТИ; кінцевий кейс «response schemas» — під нову відповідь), `test_search.py` (одна гілка; нові імена без `_`), `test_embeddings.py` (HF-ембединги, мок), `test_reranker.py` (CrossEncoder+сигмоїда, мок, поріг 0.51), `test_chunking.py` (метадані/заголовок), `test_text_extractor.py` (лише txt/md; прибрати csv/pdf/xlsx), `test_config_urls.py` (лише `DATABASE_URL`), `test_assembly.py` (без змін).

## Webhooks (лишаються — потрібні для оновлення документів)
Після видалення consumer і async-статусів `apps/webhooks/` працює синхронно, роути, URL і схеми запиту не змінюються:
- **upsert** (`rag.upsert`): для кожної цільової KB (за `collection.id` ↔ `knowledge_base.external_id` або за `{name}` в URL) викликається `ingest_document(kb_id, external_id=payload.id, text=record.text, metadata=…)`; існуючий документ знаходиться за `external_id` у цій KB (`get_documents_by_external_id` лишається), тож це оновлення, а не дубль; content-hash робить повторну доставку тієї ж події no-op.
- **Метадані:** `title`=`record.title`, `version`=`record.version`, `updated`=`record.updatedAt`, `source`=`record.url` (потрапляють у заголовок тексту; решта — `locale/url/collection/breadcrumbs` — у `documents.metadata`, як зараз).
- **remove** (`rag.delete`/`rag.remove`): `delete_document_record(doc_id)` для знайдених документів; чанки видаляються каскадом (`ON DELETE CASCADE` на `document_chunks.doc_id`) — окремого delete у векторах не треба. 404 для невідомого `external_id` (глобальний роут) і `"Nothing to remove."` (роут з `{name}`) — як зараз.
- **Відповідь:** `{"status","knowledge_base_count"}` з кодом 200 (було 202), рахуємо KB, де документ реально оновлено/видалено.
- **Помилка ембедингу/БД** → виняток у `ingest_document` → документ `failed` + 500 відповідь (CMS ретраїть); раніше це було б тихе `failed` після 202. `RAG_WEBHOOK_*` лог-маркери (`log_events.line`) лишаються.

## Зміни схеми БД
**Потрібні** — одна міграція `0006` (`down_revision="0005"`; ланцюг 0001 → 45126ff599ad → 0003 → 0004 → 0005 → 0006). Scope: єдина БД, `alembic upgrade head` (Yii2-scope не застосовні).
- `knowledge_base.mode` — `DROP COLUMN` (було `String(10) NOT NULL`).
- `documents.content_hash` — `String(64)`, nullable, без default (існуючі рядки = NULL → ніколи не «no-op», тобто перевезуться при повторному ingest).
- `document_chunks.embedding` — `TYPE vector(1024)` (було 1536; bge-m3). Векторів різних моделей змішувати не можна → `TRUNCATE document_chunks` і `UPDATE documents SET status='failed', chunks_count=0, error='Embedding model changed: re-submit the document.'` — той самий прийом, що в `0004._switch_model` (взяти за зразок; не імпортувати, бо `_`-імʼя і міграції незалежні).
- Індексів/FK не додаємо (HNSW — ні, див. розбіжності). `ix_document_chunks_*` не чіпаємо.
- **Reversibility:** `downgrade()` — повернути `mode` (спершу nullable, `UPDATE … SET mode='internal'`, потім NOT NULL), `vector(1536)` + `TRUNCATE`, `DROP COLUMN content_hash`; дані чанків при цьому втрачаються (похідні, відновлюються ре-інгестом) — зазначити в docstring.
- **Backfill:** не потрібен; ре-ingest усіх корпусів обовʼязковий після апгрейда.
- Нова БД: 0003 (1024) → 0004 (1536) → 0006 (1024) — коректно; перевірити `alembic upgrade head` з нуля і `downgrade -1 && upgrade head`.

## Implementation steps
1. Знімок `cp -a rag /tmp/rag.orig`; зафіксувати список файлів цього плану як чекліст код-ревʼю.
2. Видалення (без залежностей): consumer, watchdog, settings, file_downloader, FAQ-скрипт/xlsx, `docs/agent`, cicd/Jenkinsfile/crt/uv.lock, `runtime/` + їхні тести.
3. Власні `logger.py`/`auth.py`/`health.py`; перепідключити імпорти `meestcn_*` → локальні в `app.py`, `search/`, `documents/`, `knowledge_base/`, `common/`; `config.py`, `pyproject.toml`, `.env.example` — без `meestcn`/RabbitMQ/OpenAI/Jina.
4. Схема: прибрати `mode` з KB-моделі/docs/urls/sql; `content_hash` у `DocumentModel`; `VECTOR_SIZE=1024`; міграція `0006` (db-migration агент).
5. ML: HF-ембединги в `vector_storage_service.py`; CrossEncoder-реранкер + сигмоїда у `search_service.py`.
6. Пошук: єдиний шлях (rerank → цілі документи), спрощені `docs.py`/`urls.py`/`formatting.py`.
7. Інгест: `ingest_service.py` (заголовок + hash + idempotency), `text_extractor` лише txt/md, REST-ендпоінти документів і **webhooks** синхронні, CLI `src/rag/ingest.py`.
8. Fixtures `evals/fixtures/corpus/*`.
9. Інфра/доки: compose, Makefile, start.sh, entrypoint, Dockerfile, README, CHANGELOG, service-overview, `docs/http/*`.
10. Тести: видалити/оновити за списком, додати `test_ingest.py`.
11. Перевірки (нижче) і `diff -ru /tmp/rag.orig rag` для самоперевірки.

## Перевірки
```bash
cd rag && uv sync --group test            # без приватного індексу, без meestcn-*
grep -rniE 'meestcn|itstep|pika|kombu|rabbit|jina|openai|milvus|redis|runner|spire|pdfplumber' src test pyproject.toml .env.example docker-compose.yml Dockerfile Makefile  # має бути порожньо (крім історичних міграцій)
uv run ruff check src test && uv run pytest -q test/
docker compose up -d postgres && (cd src && uv run alembic upgrade head && uv run alembic downgrade -1 && uv run alembic upgrade head)
make run   # curl /health?token=… → "db":"pass"
cd src && uv run python -m rag.ingest ../../evals/fixtures/corpus --knowledge-base fixtures   # повтор → no-op ("unchanged")
# POST /knowledge_base/fixtures/search: один запит про правило → в тексті обидва policy_v1/v2 із version/updated у заголовку
```
Перший запуск моделей тягне ~2.3 GB (bge-m3) + ~2.3 GB (reranker) з HF Hub — потрібен інтернет і диск; реранкер на CPU 20–30 с/запит (свідомий компроміс постановки).

## Рішення розробника (відкритих питань немає)
1. **Фреймворк — FastAPI лишається** (без порту на Flask); `meestcn_*` замінюються власними `logger.py` / `auth.py` / `health.py`; itstep-пакети не копіюємо.
2. **`python -m rag.ingest`** → `src/rag/ingest.py` (+ `src/rag/__init__.py`), запуск з `src/` або через `PYTHONPATH=rag/src`. URL лишається `/knowledge_base/{name}/…`; `tasks/02-mcp.md` і `tasks/03-assistant.md` правляться **окремо, не в цій задачі**.
3. **Webhooks ЛИШАЄМО** (оновлення документів), див. розділ «Webhooks». Видаляємо: watchdog, `/settings`, `file_url`, FAQ-xlsx + `ingest_faq_xlsx.py`, `docs/agent/`, Meest-домен, статуси `processing/deleting`.

## Risks
- **Python-правила vs перенесений/наявний код:** `from __future__ import annotations` обовʼязковий у кожному *новому/зміненому* файлі; імена з лідуючим `_` (`_rerank`, `_get_reranker`, `_expand_to_documents`, `_get_text`) у змінених файлах перейменувати у публічні (разом із тестами, що їх імпортують, напр. `test_search.py`); у незмінених не чіпати (немає масового `sed`). Типізація параметрів/повернень без `Any`; `try/except: pass` не допускати.
- **`rag.ingest` vs `src/`:** без пакета `rag/` у `PYTHONPATH` команда з постановки не знайде модуль; `package=false` у uv → нічого не інсталюється, шлях задається cwd/`PYTHONPATH`. Імена `rag` (папка проєкту) і `rag` (пакет у `src/`) не конфліктують, якщо cwd = `src/` або `PYTHONPATH=rag/src`.
- **`sentence-transformers==3.1.1`** (пін з еталона) може конфліктувати з новішими `transformers`/`langchain-huggingface`/`torch` CPU — перевірити `uv sync`; при конфлікті послабити пін і зафіксувати в CHANGELOG.
- **Втрата даних при апгрейді 0006:** `TRUNCATE document_chunks` + повний ре-інгест (як 0004). Прод-БД з Jina/OpenAI-векторами стає порожньою до ре-інгесту.
- **Контракт ламається без аліасів:** 202→sync-відповіді документів і webhooks (200), `mode`/`rerank`/`results[]` зникають. Споживачі (`meestcn_rag_client`, CMS) тут не живуть — але `mcp/`/`assistant/` мають читати лише `{"result": str}`.
- **Синхронний ingest у HTTP-запиті** (REST і webhooks) — завантаження bge-m3 (холодний старт десятки секунд) і ембединг блокують запит; можливий таймаут CMS-webhook на першій події після старту (прогріти модель при старті або ретрай CMS); для великих пачок використовувати CLI. Паралельні події одного `external_id` можуть гонитись — на старті не вирішуємо.
- **Реранкер на CPU** 20–30 с/запит (`RERANKER_CANDIDATES=20`) — упирається в таймаут MCP/assistant; поріг 0.51 відкалібровано на golden-сеті еталона (bge-m3 + сигмоїда), на нашому корпусі не перевірено.
- **`.env` у корені містить реальний `OPENAI_API_KEY`** — не копіювати/не публікувати; перед здачею прибрати (проєкт не git, `.gitignore` не страхує архів).
- **HNSW свідомо не додаємо** (постановка радить): `WHERE knowledge_base_id` фільтрує після ANN-скану і може повернути <k рядків; на курсовому корпусі exact scan достатньо.
- `datetime.utcnow` застарів з Python 3.12 — на 3.11 працює; не чіпаємо.

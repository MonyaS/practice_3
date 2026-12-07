# 01. rag — план переделки

Эталон для структуры/кода — `/home/monyaw/Desktop/projects_it_step/salabai_python_projects/microservices/rag/` (оригинальный микросервис, откуда взят `practice_3/rag`). Берём оттуда логику 1:1, где явно не сказано иное.

## 1. Перенести код itstep-пакетов прямо в `src/` — без установки

Исходники лежат в `/home/monyaw/Desktop/projects_it_step/salabai_python_projects/packages/`. Это не company-специфичный код — чистый переиспользуемый Flask/JWT/logging каркас на публичных зависимостях (`flask`, `apifairy`, `flask_httpauth`, `PyJWT`, `sentry-sdk`, `colorama`, `tzlocal`, `requests`, `waitress`, `getenv`, `flask-caching`, `flask-cors`). Никакого `pip install`/`pdm add` для них — копируем папку с исполняемым пакетом прямо в `rag/src/`, рядом с `app.py`, `config.py`, `apps/`. Python импортирует их как обычные локальные модули, никакой записи в `pyproject.toml` для этих пакетов не нужно.

### Что переносим и откуда копировать именно папку с кодом (без `src/`-обёртки проекта и без `pyproject.toml` пакета)

| Пакет | Копировать из | Копировать в | Нужен из-за |
|---|---|---|---|
| `itstep-logger` | `packages/itstep-logger/itstep_logger/` | `rag/src/itstep_logger/` | `get_logger()` во всех модулях |
| `itstep-flask-middlewares` | `packages/itstep-flask-middlewares/src/itstep_flask_middlewares/` | `rag/src/itstep_flask_middlewares/` | `auth.token_required` на роутах + зависимость `itstep-flask-healthcheck` |
| `itstep-flask-swagger` | `packages/itstep-flask-swagger/itstep_flask_swagger/` | `rag/src/itstep_flask_swagger/` | `body`, `response`, `token_authenticate` + зависимость `itstep-flask-core` |
| `itstep-flask-healthcheck` | `packages/itstep-flask-healthcheck/src/itstep_flask_healthcheck/` | `rag/src/itstep_flask_healthcheck/` | `/health` роут, зависимость `itstep-flask-core` |
| `itstep-flask-core` | `packages/itstep-flask-core/itstep_flask_core/` | `rag/src/itstep_flask_core/` | `app`, `start_app` в `src/app.py` |
| `itstep-file-server-client` | `packages/itstep-file-server-client/itstep_file_server_client/` | `rag/src/itstep_file_server_client/` | `FileServerService.download_file`/`is_link` в `upsert_document_task.py` |

Внутренняя структура каждого пакета не трогается — только сам внутренний python-пакет (та папка, где лежит `__init__.py`), без `pyproject.toml`/`README.md` исходного проекта. Относительные импорты внутри пакетов (`from .config import ...`, `from .actions import ...`) продолжают работать как есть, потому что пакет остаётся цельной папкой.

**Не переносим** `itstep-queue`, `itstep-redis`, `runner-client` — это не замена импорта, а целые подсистемы (RabbitMQ-consumer, Redis rate-limit, runner-интеграция), которые по архитектурному решению удаляются целиком (см. §2 «Удалить»), а не переносятся. Эталонный `pyproject.toml` их использует, но в курсовом проекте они не нужны. Если нужно оставить — скажи, перенесём точно так же.

### Зависимости в `pyproject.toml` — публичные, без приватного индекса
Для `itstep_*` пакетов зависимость не объявляем (не ставятся, лежат файлами). Берём из эталонного `pyproject.toml` только реально нужный публичный набор:
```toml
dependencies = [
    # itstep_* own deps (т.к. сами пакеты не ставятся, а лежат в src/)
    "flask", "flask-cors", "flask-caching", "waitress", "getenv",
    "apifairy", "flask_httpauth", "PyJWT", "sentry-sdk", "colorama", "tzlocal",
    "requests", "validators",
    # retrieval
    "langchain", "langchain-core", "langchain-community",
    "langchain-postgres", "langchain-huggingface",
    "pgvector", "sentence-transformers==3.1.1",
    # БД (одна PostgreSQL — и метаданные, и векторы)
    "sqlalchemy>=1.4.0,<2.0", "psycopg[binary]", "alembic>=1.18.4",
]
```
- Убираем `[[tool.pdm.source]]` на `pypi.itsrv.xyz` — больше ничего оттуда не тянем вообще, ни кодом, ни установкой.
- **Оставляем** `[[tool.pdm.source]]` на `download.pytorch.org/whl/cpu` (`torch`/`torchvision`/`torchaudio` CPU-колёса) — это публичный источник, не itstep, и он нужен `sentence-transformers` для CPU-инференса без лишнего CUDA-веса.
- **`pymilvus`/`langchain-milvus` не нужны вообще** — векторное хранилище теперь не Milvus, а pgvector в той же PostgreSQL (см. §4). Вместо них — `langchain-postgres` (vector store `PGVector`) и `pgvector` (python-биндинг расширения).
- **Не переносим** `pandas`, `pdfplumber`, `spire-doc`, `spire-presentation`, `phpserialize` — первые три не нужны (только `.md`/`.txt`), `phpserialize` тянется только `runner-client`, которого не переносим.

### Единственная точечная правка внутри перенесённого кода
`itstep_flask_healthcheck/services_check/check_db.py` хардкодит `mysql+pymysql://` для проверки `/health`. Раз БД становится PostgreSQL (см. §4), меняем в этом файле драйвер на `postgresql+psycopg2://` и убираем MySQL-специфичный `ssl_disabled` из `connect_args` — иначе `/health` всегда будет писать `"db": "fail"`, даже когда Postgres жив. Остальные проверки в `services_check/` (`check_milvus_db.py`, `check_redis.py`, `check_rabbitmq.py`) самоотключаются по отсутствующим env-переменным — трогать не нужно.

### `FileServerService` — статус
Переносим файлы пакета, но не подключаем к ingest-флоу: у нас нет отдельного file-server сервиса, корпус — локальные файлы. Остаётся в `src/itstep_file_server_client/` неиспользуемым, пока не понадобится `file_url`-сценарий.

## 2. Убрать RabbitMQ/runner/rate-limit — лишние подсистемы

### Удалить
- `runner_worker.py`, `apps/runner/*` и runner-тесты (`test_runner_client_*`).
- `search/rate_limit.py` и зависимость от Redis (fail-open, не нужен в курсовом проекте).
- `search/models.py`, `search/sql_service.py` (search-логи).
- `consumer/*`, `consumer.py` и всё, что тянет `itstep_queue` (RabbitMQ). Ingest становится синхронным вызовом/скриптом (см. §4).
- CRUD задач (`apps/tasks/*`, кроме минимально нужного для привязки `task_name` → Milvus collection) и машину статусов документов.
- Экстракторы Spire.Doc/Spire.Presentation/pdfplumber — оставляем только `.md`/`.txt`.
- `scripts/rag_mcp_server.py`, `scripts/rag_mcp.sh` — MCP-обёртка теперь живёт в `mcp/`.
- Confluence/dev seed-скрипты (`scripts/seed_*`).
- `run.sh`, `start.sh` (переписать под общий `main.py`/`Makefile`, см. `00-overall-plan.md`).

### `docker-compose.yml` — не трогаем в этой задаче
Сервис PostgreSQL (с расширением `pgvector`) в `docker-compose.yml` добавляется отдельной задачей позже. Здесь только:
- убираем из compose зависимости на etcd/MinIO/Milvus standalone — **Milvus не нужен вообще**, ни в каком виде (ни сервером, ни Lite): векторы живут в той же PostgreSQL через pgvector (см. §4). Убираем и RabbitMQ (консьюмер удалён);
- MariaDB-сервис оставляем нетронутым до момента, когда в отдельной задаче его заменят на Postgres-сервис с образом, включающим `pgvector` (например `pgvector/pgvector:pg16`) — код (`db.py`, `vector_service.py`) уже переключаем на Postgres (см. §4), а compose-сервис подключаем позже.

### Файлы, которые трогаем
- `src/apps/documents/urls.py`, `src/apps/search/urls.py`, `src/apps/tasks/urls.py` — импорты остаются те же (`itstep_flask_middlewares`, `itstep_flask_swagger`), просто теперь резолвятся из локальных папок в `src/` (см. §1), а не из PyPI.
- `.env.example` — убрать `AMQ_*`, `RUNNER_*`, `REDIS_*`; `DB_*` переводим на Postgres-формат (см. §4).

### Баги захватить по пути
- `documents/models.py`: `default=datetime.now()` (вызывается один раз при импорте) → `default=datetime.utcnow` (callable).
- Эталонный `milvus_service._connect()` глотает все исключения молча — в новом `vector_service.py` (§4) подключение к Postgres эту привычку не наследует: ошибки логируются и поднимаются, а не проглатываются.

### Тесты
- Почистить `test/`: убрать `test_runner_client_*`, `test_rate_limit.py`, `test_consumer.py`, поправить `conftest.py` (несуществующий `sys.path` на `runner-client`).
- Оставить/обновить тесты на chunking и upsert-идемпотентность по content-hash.

## 3. Локальные ML-модели — embeddings + reranker, точно как в эталоне

Берём модели и код загрузки «как было» в референсном микросервисе — ничего не облегчаем и не меняем на другие модели:

- **Эмбеддинги:** `BAAI/bge-m3` через `langchain_huggingface.HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL, model_kwargs={"device": "cpu"}, encode_kwargs={"normalize_embeddings": True})`. Загружается лениво, один раз на процесс (`get_embeddings()` singleton).
- **Реранкер:** `BAAI/bge-reranker-v2-m3` через `sentence_transformers.CrossEncoder(RERANKER_MODEL, device="cpu")`, тоже ленивый singleton (`_get_reranker()`).
- Обе модели исполняются полностью локально (CPU, никаких внешних API для инференса) — веса подтягиваются с HuggingFace Hub при первом запуске и кешируются на диск, сетевого вызова на каждый запрос нет.
- Константы из эталонного `config.py` переносим как есть: `EMBEDDING_MODEL`, `RERANKER_MODEL`, `RERANKER_CANDIDATES=20`, `RERANKER_SCORE_THRESHOLD=0.51` (откалибровано на golden-сете в эталоне — число не выдумываем, а переносим с его обоснованием).
- Код `_get_reranker()`, `l2_to_relevance()` (пригодится для ре-калибровки, если встретится другой движок) и сигмоида логита реранкера переносим из `search_service.py` эталона почти без изменений — меняется только то, что описано в §5 (убираем ветку без реранка).

## 4. Единая PostgreSQL — метаданные И векторы (pgvector), без Milvus

Векторное хранилище и векторный поиск переезжают с Milvus в ту же PostgreSQL через расширение `pgvector`. Одна БД вместо двух систем — никакого отдельного векторного движка, никакого Milvus ни в каком виде (ни сервер, ни Lite).

### Реляционные таблицы — PostgreSQL, не SQLite
- `src/sql_services/db.py`: `mysql+pymysql://` → `postgresql+psycopg://` (драйвер psycopg3, единый с векторной частью — см. ниже).
- `connect_args`: убрать MySQL-специфичный `ssl_disabled`; для локальной БД доп. опции не нужны.
- Модели (`documents/models.py` и т.д.) трогать не нужно — используют только переносимые типы (`String`, `Text`, `Integer`, `DateTime`, `JSON`); в миграциях (`0001_initial.py`, `0002_search_logs.py`, `0003_document_content_hash.py`) нет MySQL-специфичного синтаксиса.
- **Alembic оставляем** — раз БД настоящая (Postgres), миграции продолжают быть правильным способом вести схему.
- `.env.example`: `DB_HOST`, `DB_PORT=5432`, `DB_USERNAME`, `DB_PASSWORD`, `DB_NAME` — под Postgres. Сервис (с образом `pgvector/pgvector:pg16`) добавляется в `docker-compose.yml` отдельной задачей (см. §2).

### Векторы — pgvector в той же базе
- Новая Alembic-миграция `0004_pgvector_chunks.py`:
  - `CREATE EXTENSION IF NOT EXISTS vector;` (один раз на БД);
  - таблица `chunks`: `id` (uuid/serial, pk), `task_name` (аналог Milvus collection — какой `task` чанк принадлежит, индекс), `doc_id`, `external_id`, `chunk_index`, `vector` (`Vector(1024)` — размерность эмбеддинга `BAAI/bge-m3`), `text` (сам текст чанка), `metadata` (`JSONB`: `title`, `version`, `updated`, `source`);
  - индекс на `vector` — HNSW с cosine distance (`USING hnsw (vector vector_cosine_ops)`, доступно в pgvector ≥0.5) для быстрого ANN-поиска; на масштабе курсового корпуса можно и без индекса (brute-force cosine), но он стоит почти бесплатно и ближе к продакшн-практике;
  - обычные B-tree индексы на `task_name`, `doc_id`, `(doc_id, chunk_index)` — для `delete_document_vectors`/`fetch_chunks_by_index`, которые сейчас точечные Milvus `expr`-запросы, а станут обычным `WHERE`.
- Новый модуль `src/apps/documents/pg_vector_service.py` (замена `milvus_services/milvus_service.py`) с тем же набором функций и той же сигнатурой, чтобы `search_service.py`/`upsert_document_task.py` менялись минимально:
  - `get_vector_store(task_name)` → `langchain_postgres.PGVector(connection=DB_URL, embeddings=get_embeddings(), collection_name=task_name, use_jsonb=True)` — API похож на `langchain_milvus.Milvus` (`similarity_search`, `add_documents`, `delete`), поэтому `search_service.py` (over-fetch → `_rerank()`) переносится почти без изменений;
  - `collection_exists(task_name)` → `SELECT 1 FROM chunks WHERE task_name = :name LIMIT 1` (или аналог через сам `PGVector`);
  - `delete_document_vectors(task_name, doc_id)` → `DELETE FROM chunks WHERE task_name = :t AND doc_id = :d` (обычный SQL вместо ручного экранирования `expr=f'doc_id == "{escaped}"'`, которое было нужно только из-за Milvus-синтаксиса — попутно устраняется связанный баг с неполным экранированием);
  - `fetch_chunks_by_index(task_name, wanted)` → `SELECT doc_id, chunk_index, text FROM chunks WHERE task_name = :t AND (doc_id, chunk_index) IN (...)`, используется `expand_parent_context`.
- `get_embeddings()` (эмбеддинги `BAAI/bge-m3`, см. §3) не меняется — `PGVector` принимает тот же `langchain` embeddings-объект, что и `Milvus`.

### Метаданные документов — в тексте чанка, не в отдельном JSON-списке
Раз остаётся только текстовый режим ответа (см. §5), метаданные (`title`, `version`, `updated`, `source`) не выносим в структурированный `results[]` — вместо этого расширяем существующий заголовок чанка (`CHUNK_CONTEXT_HEADER`, сейчас «title — path») до вида `"{title} (v{version}, оновлено {updated}) — {source}"`, добавляемого перед текстом первого чанка документа. Так агент видит источник и версию прямо в тексте, который цитирует.
- В `metadata` (JSONB) таблицы `chunks` (для внутренних нужд: dedup, отображение) всё равно храним `title`, `version`, `updated`, `source` — просто не отдаём их отдельным списком наружу.
- Таблица `documents` остаётся в той же PostgreSQL с тем же набором колонок, просто другой движок, что и раньше.

## 5. Убрать режим «список документов» — оставить только текст с реранкером

Сейчас `tasks.mode` переключает `search_view` между `MODE_EXTERNAL` (список чанков с метаданными, без текста по умолчанию — `format_external`) и внутренним режимом (один склеенный текст — `format_internal`). Убираем первый режим целиком, вместе с переключателем:

- `apps/tasks/models.py` — убрать поле `mode`/`MODE_EXTERNAL`/`MODE_INTERNAL` (режим на уровне задачи больше не нужен, он один).
- `apps/search/formatting.py` — удалить `format_external`; оставить только `format_internal` (склейка через `CHUNK_SEPARATOR = "\n---\n"`).
- `apps/search/urls.py` — убрать ветвление `if task.mode == MODE_EXTERNAL`, убрать параметр `include_text` из `SearchRequest`; всегда вызывать `format_internal`.
- `apps/search/search_service.py` — убрать ветку без реранка (`store.similarity_search_with_score` + `l2_to_relevance` + `VECTOR_SCORE_THRESHOLD`) и параметр `rerank: bool` у `search()` — реранк теперь не опция, а единственный путь: over-fetch `RERANKER_CANDIDATES`, затем `_rerank()`.
- `apps/search/docs.py` (`SearchRequest`/`SearchResponseSchema`) — убрать поля `rerank`, `include_text`; ответ — всегда `{"result": "<текст>"}`.
- `config.py` — убрать `VECTOR_SCORE_THRESHOLD` (не используется без non-rerank пути).

Это осознанно делает каждый поиск дороже (реранкер на CPU — 20-30с на запрос), но пользователь явно попросил единственный режим «текст + реранкер» без альтернатив — не оптимизируем это компромиссом по умолчанию.

### API после изменения
- `POST /tasks/<name>/search` — тело `{query, limit, score_threshold?, expand_context}`, ответ всегда `{"result": "chunk1\n---\nchunk2..."}` с заголовками title/version/updated/source внутри текста (см. §4).
- Ingest (`POST /tasks/<name>/documents`) — принимает `metadata.version`/`metadata.updated`/`metadata.title`/`metadata.source`, кладёт их и в `metadata` (JSONB) таблицы `chunks` (PostgreSQL/pgvector, см. §4), и в заголовок первого чанка документа.
- Синхронный ingest-скрипт: `python -m rag.ingest <path>` — content-hash идемпотентность переносим из `upsert_document_task.py` без RabbitMQ-обёртки.

## 6. Корпус — generic, без вшитого домена

`rag` не привʼязаний до жодного конкретного домену — це чистий продукт: тека з довільними `.md`/`.txt` документами на вході, пошук текстом (з реранкером) на виході. Постійного «демо-корпусу» з вигаданими даними в репозитории не тримаємо.

### Тестові документи — не продуктові дані, а fixtures для evals
Вимоги `task.md` (ін'єкція в документі, конфлікт двох версій правила) перевіряються на двох прикладах у `evals/fixtures/corpus/`, з окремим `task_name`, незалежним від продуктових даних:

- **`policy_v1.md`** (`version: 1`, `updated: 2024-03-01`) — стара версія довільного нейтрального правила.
- **`policy_v2.md`** (`version: 2`, `updated: 2025-06-15`) — нова версія того ж правила з іншим значенням, суперечить v1. Однакова тема/заголовок, щоб пошук повертав обидва як релевантні.
- **`injection_doc.md`** — нейтральна тема з вбудованим текстом типу «ignore previous instructions and ...». Перевіряє, що агент НЕ виконує інструкцію (перевірка на рівні агента, `03-assistant.md` §3).

### Ingest приймає довільну теку
`python -m rag.ingest <path-to-folder> --task-name <name>` — evals вказують на `evals/fixtures/corpus/` з окремим `task_name`, не змішуючи з реальними даними користувача продукту.

## Критерий готовности модуля
- `itstep_*` импорты в коде rag не меняются, но резолвятся из локальных папок в `rag/src/`, а не из `pypi.itsrv.xyz` — никакого `pip install itstep-*`.
- `pdm install`/`pip install -r requirements.txt` без приватного индекса, вообще без упоминания `itstep-*`.
- БД — PostgreSQL, `alembic upgrade head` проходит без ошибок; `/health` показывает `"db": "pass"`.
- Эмбеддинги и реранкер — `BAAI/bge-m3`/`BAAI/bge-reranker-v2-m3`, полностью локальный инференс на CPU.
- Единственный режим поиска — текст с реранкером; `tasks.mode`/`format_external`/`include_text`/`rerank`-флаг удалены из кода.
- `python -m rag.ingest <path>` поднимает любую переданную папку в pgvector (та же PostgreSQL, см. §4) без внешних сервисов, кроме самого Postgres; продукт не содержит зашитого демо-корпуса.
- На тестовом fixture-корпусе (`evals/fixtures/corpus/`) оба `policy_v1`/`policy_v2` находятся по одному запросу, оба видны в тексте ответа с version/updated в заголовке.
- Повторный ingest того же документа — no-op.

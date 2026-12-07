# Changelog

Фіксуємо зміни, які вимагають дій від розробників або впливають на розгортання.
Нове - зверху.

## 2026-12-07 - Локальні моделі, один режим пошуку, синхронна індексація

### Потрібна дія

- **Міграція `0006`** (`0006_local_models_single_mode`): видаляє `knowledge_base.mode`, додає
  `documents.content_hash`, змінює `document_chunks.embedding` з `vector(1536)` на `vector(1024)`.
  **Усі чанки видаляються (TRUNCATE), а документи з чанками позначаються `failed`** - їх треба проіндексувати
  заново (`python -m rag.ingest ...`, REST або вебхуки). Документи в статусі `deleting` видаляються.
- **Ембединги й реранкер - локальні** (`BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3`, CPU). Моделі завантажуються
  з Hugging Face при першому використанні; змонтуйте том під `HF_HOME` (в compose - `hf_cache`).
- **Прибрано змінні:** `OPENAI_*`, `JINA_*`, `AMQ_*`/`RABBITMQ_URL`, `WATCHDOG_*`, `FILE_*`, `SENTRY_DSN`,
  `PROJECT_ALIAS`. Ключ OpenAI, що лежав у `.env`, треба відкликати.
- **Контейнер `consumer` більше не існує** (RabbitMQ прибрано): ролі `api` і `migrate`.

### Зміни API

- Пошук один: `POST /knowledge_base/{name}/search` -> `{"result": "<цілі документи>"}`; без `rerank`/режимів.
  `score_threshold` за замовчуванням 0.51.
- Документи: `POST .../documents` -> 201 (синхронно), `POST .../documents/{doc_id}` -> 200, `DELETE` -> 200
  `{"doc_id", "deleted": true}`. Поле `content` обов'язкове (`file_url` прибрано). Повтор того самого тексту -
  no-op (`"unchanged": true`).
- Вебхуки лишилися, але працюють синхронно і відповідають 200.
- Прибрано `/settings`, watchdog, `mode` у базах знань.
- Новий CLI `python -m rag.ingest <path> --knowledge-base <name>` (ідемпотентний).

## 2026-11-11 — Перейменування Tasks → KnowledgeBase

### ⚠️ Потрібна дія

- **Реліз `meestcn-rag-client`.** Клієнт має ходити на нові URL і читати нові поля (див. нижче).
- **Вебхуки CMS.** Перенастроїти URL підписок на `/knowledge_base/{name}/webhook_update`
  (і `/knowledge_base/webhook_update` для маршрутизації за колекцією). Старі `/tasks/...` після релізу
  відповідають `404` — вебхуки не доходитимуть, доки URL не змінено; час деплою узгодити з CMS.
- **Дренаж черги перед деплоєм.** Повідомлення `UpsertDocument` зі старим `task_id`, що лишилися в черзі
  `rag_tasks`, після деплою падають у `failed` з `Message has no 'knowledge_base_id'; re-submit the document.`
  (consumer читає лише `knowledge_base_id`, коду для двох ключів немає). `DeleteDocument` не залежить.
- **Міграція `0005`** (`0005_rename_tasks_to_knowledge_base`): застосується на старті з `RUN_MIGRATIONS=1`.
  Лише `RENAME` (таблиця, колонки, PK/FK, індекси), дані не змінюються, downgrade повний.
- **Rolling deploy неможливий.** Міграція стартує на першому pod-і, поки старі pod-и ще шукають `tasks`/`task_id`
  і падають. На цей реліз — короткий downtime або стратегія `Recreate` для api і consumer.
- **Зворотної сумісності немає.** Див. «Що змінилось».

### Що змінилось

- Домен «іменована векторна база»: `tasks` → `knowledge_base` (таблиця `knowledge_base`, однина), `task_id` →
  `knowledge_base_id` (колонка в `knowledge_base`, `documents`, `document_chunks`; ключ метаданих чанка;
  ключ повідомлення `UpsertDocument`; поле у відповідях API).
- Ендпоінти: `/tasks/*` → `/knowledge_base/*` (CRUD, `/documents`, `/search`, `/webhook_update`).
- Відповідь вебхука: `tasks_count` → `knowledge_base_count`.
- CLI `src/ingest_faq_xlsx.py`: `--task` / `--create-task` → `--knowledge-base` / `--create-knowledge-base`;
  `make ingest-faq task=` → `knowledge_base=`.
- Черга RabbitMQ (`{PROJECT_ALIAS}_tasks`), `process_task`, `BaseTask`, `UpsertDocumentTask`, ключ `type` не змінювались.

## 2026-11-11 — Watchdog індексації: події для алертів у Kibana

### ⚠️ Потрібна дія

- **DevOps.** Налаштувати алерти в Kibana за полем `message` — перелік подій і правил у
  [docs/alerts.md](docs/alerts.md). Нових подів, секретів чи мережевих доступів не треба.
- **DevOps, values-файл.** Base-образу `rag-base` більше немає: прибрати секцію `test`
  (`test.image`) з values-файлу RAG — тести тепер ганяються всередині `docker build`.
- **Локально.** PAT у `~/.netrc` для `meestcn-*` більше не потрібен; uv має довіряти внутрішньому
  CA — `SSL_CERT_FILE` на бандл з `docker/*.crt` (README → «Доступ до внутрішнього PyPI»).

### Що змінилось

- У процесі API при `WATCHDOG_ENABLED=1` (увімкнено в `cicd.yaml`) працює фоновий потік:
  раз на хвилину пише `RAG_HEARTBEAT` і `RAG_ALERT` (застряглі документи, черга без
  consumer-ів або що не розбирається, нові `failed`, недоступні БД/RabbitMQ). Серед кількох
  подів API працює один — через advisory-лок PostgreSQL.
- Пошук і вебхук пишуть `RAG_SEARCH_ERROR`, `RAG_WEBHOOK_REJECTED`, `RAG_WEBHOOK_ERROR`.
- `meestcn-logger` 1.1.0: лог у **stdout** без ANSI-кодів (було stderr з кольорами), у Sentry
  подіями йдуть лише ERROR і вище (було — кожен INFO).
- **Без base-образу.** `Dockerfile` сам ставить залежності: пакети `meestcn-*` — з реєстрів їхніх
  проєктів (299–303), які читаються анонімно (як `meestcn-kafka-sdk`), тож Jenkins збирає образ
  звичайним `docker build` без секретів. Тести (`ruff` + `pytest`) — стадія `test` у збірці.
  `Dockerfile.base` видалено; внутрішній CA — у `docker/*.crt`; `allow-insecure-host` для
  `gitlab.mcn.lan` прибрано (TLS перевіряється).
- Нові змінні: `WATCHDOG_ENABLED`, `WATCHDOG_INTERVAL_SECONDS`, `WATCHDOG_STUCK_MINUTES`,
  `WATCHDOG_QUEUE_STUCK_MINUTES`, `WATCHDOG_RABBITMQ_TIMEOUT`, `WATCHDOG_DB_TIMEOUT_SECONDS`.

## 2026-09-29 — Лише хмарні моделі: OpenAI embeddings + Jina rerank

### ⚠️ Потрібна дія

- **Секрети.** У Vault потрібні `OPENAI_API_KEY` (ембединги, без нього не працюють ні інгест,
  ні пошук) і `JINA_API_KEY` (реранк). З кластера — вихід на `api.openai.com` і `api.jina.ai`.
- **Переіндексація.** Міграція `0004` міняє `embedding` на `vector(1536)`, очищає
  `document_chunks` і переводить усі документи в `failed` з помилкою
  `Embedding model changed: re-submit the document.` — їх треба завантажити заново.
- **Base-образ.** Змінився `uv.lock` — перезібрати `rag-base` і підняти тег у `Dockerfile`.
  Образ застосунку зменшується з ~11 ГБ до ~0,9 ГБ.
- **values-файл.** NFS-том з кешем моделей (`HF_HOME`) більше не потрібен; ліміти пам'яті
  `api`/`consumer` можна знизити з кількох ГБ до ~512 МБ, CPU — до часток ядра.
- **Локально.** Том `hf_cache` більше не використовується: `docker volume rm rag_hf_cache`.

### Що змінилось

- Ембединги — OpenAI `text-embedding-3-small` (1536) замість локальної `BAAI/bge-m3`.
- Реранк — тільки Jina API. Прибрано ONNX-реранкер, torch-fallback, `src/export_reranker.py`
  і змінні `RERANKER_PROVIDER` / `_MODEL` / `_MAX_LENGTH` / `_THREADS` / `_BATCH_SIZE` / `_ONNX_DIR`.
  Дефолт `RERANKER_SCORE_THRESHOLD` — `0` (було `0.3` під sigmoid): Jina оцінює нерелевантні пари
  нижче нуля, тож `0` відсікає лише їх; точніше поріг не калібрувався.
- Прибрано прогрів моделей: `PRELOAD_MODELS`, `GET /ready`, `503` у пошуку.
- Залежності: без `torch`, `sentence-transformers`, `optimum[onnxruntime]`, `langchain-huggingface`,
  `langchain`, `langchain-community`; додано `langchain-openai`.
- `/settings`: секції `embeddings` і `reranker` замість `models`; `secrets_set` містить `OPENAI_API_KEY`.
- `query` у пошуку обмежено 8000 символами (вхідний ліміт OpenAI — 8191 токен).

## 2026-09-28 — Milvus → PostgreSQL + pgvector

### ⚠️ Потрібна дія

- **pgvector на сервері PostgreSQL.** Міграція `0003` виконує `CREATE EXTENSION IF NOT EXISTS vector`
  і створює таблицю `document_chunks`. На dev/prod розширення має бути встановлене (і дозволене
  користувачу сервісу); локально compose тепер бере образ `pgvector/pgvector:pg17`.
- **Переіндексація.** Вектори з Milvus не переносяться: після деплою всі документи треба завантажити
  заново (для FAQ — `make ingest-faq`). Повідомлення в черзі, опубліковані до деплою, з'їдаються:
  upsert без `task_id` переводить документ у `failed`, delete працює як і раніше.
- **Base-образ.** Змінився `uv.lock` (прибрано `langchain-milvus`/`pymilvus`, додано
  `langchain-postgres`/`pgvector`) — перезібрати `rag-base` і підняти тег у `Dockerfile`.
- **Локальна інфраструктура.** Milvus, etcd і MinIO прибрано з compose; старі томи можна видалити:
  `docker compose down` і `docker volume rm` для `*_etcd_data`, `*_minio_data`, `*_milvus_data`.
  `MILVUS_URL` / `MILVUS_DB_*` більше не читаються.

### Що змінилось

- Одна таблиця `document_chunks` (`DocumentChunkModel`) замість колекції на задачу; кожен пошук
  фільтрує за `task_id`. Поле `milvus_collection` зникло з задачі та з відповіді API.
- Чанки видаляються каскадом (FK на `documents`), тож `DELETE /tasks/{name}` і видалення документа
  не роблять окремого очищення векторів.
- Пошук без реранку: score і далі — косинусна схожість у `[-1, 1]` (PGVectorStore повертає
  distance, сервіс перераховує `1 - distance`).
- `/health` більше не має `milvus_db`, `/settings` — секції `milvus`.

## 2026-09-24 — CI/CD через спільну бібліотеку `cicd`

### ⚠️ Потрібна дія: збірка образу змінилась

Залежності переїхали в окремий base-образ `registry2.mcn.lan/forwarding/rag-base:<ver>`.
Пайплайн збирає лише `Dockerfile` (base + `src`), без BuildKit і без секретів. Локально:

```bash
export PYPI_PASSWORD=glpat-...
DOCKER_BUILDKIT=1 docker build -f Dockerfile.base \
  --secret id=pypi_password,env=PYPI_PASSWORD \
  -t registry2.mcn.lan/forwarding/rag-base:0.1.0 .
```

Перезбирати base потрібно тільки після зміни `uv.lock`; тег оновлюється у двох місцях —
`ARG BASE_IMAGE` у `Dockerfile` і `test.image` у values-файлі бібліотеки.

### Прогрів моделей став фоновим

`PRELOAD_MODELS=1` більше не блокує старт HTTP. `app.py` запускає завантаження ембедингів
і реранкера в окремому потоці (`apps/common/warmup.py`), тож `/ping` відповідає одразу.
Поки моделі вантажаться, `POST /tasks/{name}/search` віддає `503` з поясненням; стан
прогріву — на новому `GET /ready`. Consumer вантажить ембединги синхронно, як і раніше.

У base-образі виставлено `TOKENIZERS_PARALLELISM=false` — форк усередині tokenizers при
вже відкритому gRPC-каналі до Milvus небезпечний, а тепер ці дві події можуть збігтись.

### Міграції: advisory lock + `RUN_MIGRATIONS`

`migrations/env.py` бере session-level `pg_advisory_lock` перед `run_migrations()`, тож
кілька процесів можуть викликати `alembic upgrade head` одночасно. `docker-entrypoint.sh`
накочує міграції в ролях `api` і `consumer`, якщо `RUN_MIGRATIONS=1`.

Локально нічого не змінилось: `RUN_MIGRATIONS` за замовчуванням `0`, а `start.sh` як і
раніше викликає `alembic upgrade head` сам.

## 2026-09-23 — tools/ingest-faq-xlsx

`src/ingest_faq_xlsx.py` (`make ingest-faq f=... task=...`) вантажить FAQ-таблицю
(Category / Query / Answer) у задачу через API: один документ на відповідь з усіма
формулюваннями запитання, `--replace` для повторного завантаження, `--wait` для очікування
інгесту. Нова залежність `openpyxl` — вона ж потрібна pandas для інгесту xlsx через `file_url`
(раніше падало з `Missing optional dependency 'openpyxl'`).

## 2026-09-23 — search/whole-documents

Пошук в **internal**-режимі повертає повні тексти документів, а не окремі фрагменти: чанки
знайдених документів дістаються з Milvus за `doc_id` і склеюються (перекриття
`CHUNK_OVERLAP` прибирається), один документ у видачі — один раз, з score найкращого
фрагмента. `limit` тепер означає кількість документів. Причина: відповідь довша за
`CHUNK_SIZE` розрізалась навпіл, і бот бачив лише частину (наприклад, інструкцію для ПК без
мобільної). Формат відповіді не змінився (`{"result": "...\n---\n..."}`), external-режим без змін.
Переінгест не потрібен.

## 2026-09-22 — perf/onnx-reranker

### ⚠️ Потрібна дія: один раз зібрати ONNX-реранкер

Реранкер `BAAI/bge-reranker-v2-m3` тепер виконується через ONNX Runtime з int8-квантизацією
замість torch `CrossEncoder`, а кандидатів для переранжування стало 8 замість 20
(`RERANKER_CANDIDATES`, тепер змінна оточення). Пошук з `rerank=true` на CPU: ~1 с замість
~5–7 с. Нова залежність — `optimum[onnxruntime]` (`uv sync`).

Поведінкова зміна: раніше `CrossEncoder` сам застосовував сигмоїду, а `_rerank` — ще одну, тому
всі оцінки лягали в ~0.5–0.75 і `score_threshold=0.3` нічого не відсікав. Тепер оцінка — чесна
релевантність 0..1 (нерелевантні чанки ~0.01), і поріг працює: у видачі може бути менше
`limit` фрагментів. Якщо релевантні чанки сидять глибоко у векторному ранжуванні (довгі чанки
з кількома темами), підніміть `RERANKER_CANDIDATES` або розбийте документи дрібніше.

ONNX-модель не качається з HuggingFace, її треба зібрати один раз у кеш моделей (~11 ГБ RAM,
~2 хв, результат ~550 МБ):

```bash
make export-reranker                                      # локально → ~/.cache/huggingface/onnx/...
docker compose --profile tools run --rm export-reranker   # Docker → том hf_cache, потім restart api
```

Без цього кроку API працює як раніше (torch, повільно) і пише warning на старті. Шлях —
`RERANKER_ONNX_DIR`. Квантизувати треба на тій же архітектурі CPU, що й прод (x86_64 → AVX-512
VNNI, aarch64 → ARM64); сам граф переносимий.

## 2026-09-15 — chore/drop-ci (MR !5)

- Підключення одним рядком: `DATABASE_URL`, `RABBITMQ_URL`, `MILVUS_URL` (для k8s-секретів).
  Розрізнені `DB_*` / `AMQ_*` / `MILVUS_DB_*` далі працюють, але URL має пріоритет; `DB_DRIVER`
  з `DATABASE_URL` виставляється сам. `.env.example` переведено на URL — локальний `.env`
  можна не чіпати, або замінити блок підключень на три рядки з `.env.example`.
- GitLab CI (`.gitlab-ci.yml`) видалено. На раннері без нормального кешу кожен прогін качав
  ~2 ГБ залежностей (7–10 хв на джобу) і впирався в диск. `ruff` і `pytest` ганяємо локально
  (`make lint`, `make test`) перед пушем; якщо CI знадобиться — робити prebuilt-образ із
  залежностями, а не кеш.

## 2026-09-15 — chore/uv

### ⚠️ Потрібна дія: pdm → uv

Менеджер залежностей замінено на **uv** — стандарт відділу (pzk-parser-commercial, photoreport
уже на ньому), швидший у рази і з тим самим патерном Dockerfile/CI. `pdm.lock` видалено,
джерело правди — `pyproject.toml` + `uv.lock`.

```bash
brew install uv                       # або: curl -LsSf https://astral.sh/uv/install.sh | sh
# креди до внутрішнього PyPI — ~/.netrc або UV_INDEX_MEESTCN_USERNAME/PASSWORD (див. README)
rm -rf .venv && uv sync --group test
```

Команди: `uv sync` (замість `pdm install`), `uv lock` (замість `pdm lock`), `uv run …`
(замість `pdm run …`); короткі — у `Makefile` (`make help`). Індекс `meestcn` у `pyproject.toml`
позначений `explicit`, тому pypi.org лишається дефолтом без жодних перейменувань.
Старий конфіг pdm можна прибрати: `pdm config --delete pypi.meestcn.password`.

## 2026-09-15 — chore/repo-cleanup

### ⚠️ Потрібна дія: джерело внутрішнього PyPI перейменовано `pypi` → `meestcn`

Джерело в `pyproject.toml` називалось `pypi`. Для PDM таке ім'я **підміняє pypi.org**, тому
всі 127 пакетів ставились через GitLab, який редіректив невідомі йому пакети на публічний PyPI
(повільно, крихко, і в Docker це ламалось на 401). Тепер pypi.org — дефолт, а GitLab
використовується лише для `meestcn-*`.

Кожен, хто вже клонував репо, один раз виконує:

```bash
pdm config pypi.meestcn.username __token__
pdm config pypi.meestcn.password glpat-...      # PAT зі scope read_api
pdm lock --check || pdm lock -G :all
pdm install -G test
```

Старі ключі `pypi.pypi.*` можна прибрати: `pdm config --delete pypi.pypi.username`,
`pdm config --delete pypi.pypi.password`.

### Інше

- `requirements.txt` видалено — джерело правди лише `pyproject.toml` + lock-файл.
- Документація: `docs/service-overview.md` (було `rag_service_documentation/confluense_doc`),
  приклади запитів `docs/http/` (було `rest/`).
- pdm-скрипти + `Makefile` (`make help`) (pdm-скрипти пізніше замінено на `make`, див. вище).
- Docker: multi-stage образ, non-root `appuser`, ролі entrypoint `api | consumer | migrate`;
  міграції — окремим одноразовим контейнером `migrate`, а не при старті `api`.
  Пароль PyPI при збірці — BuildKit-секрет `pypi_password` (env `PYPI_PASSWORD`).
- Базовий образ закріплено на `python:3.11-slim-bookworm` (у trixie інша версія ICU для Spire).
- CI: один пайплайн на зміну (MR-пайплайн має пріоритет) — пізніше CI прибрано, див. вище.

## 2026-09-15 — MR !1 (review/postgres-and-fixes)

- MySQL → PostgreSQL 16 (SQLAlchemy 2.0 + psycopg 3), одна initial-міграція.
- Реалізовано інгест з `file_url`; вебхук CMS з маршрутизацією за `task.external_id`.
- Milvus: явна метрика COSINE; валідація імені задачі; 201/202/409/422 замість 200/500.
- `GET /ping` (liveness без токена); `PRELOAD_MODELS` — прогрів моделей на старті.
- Тести переписано під Pydantic/FastAPI (78 тестів); документація й `.http` синхронізовані з кодом.
- Внутрішні пакети: `meestcn-fastapi-core` 1.0.2, `meestcn-fastapi-healthcheck` 1.0.2,
  `meestcn-rag-client` 1.0.3 — виправлено пакування підпакетів (потрібні саме ці версії).

# feat: rag — перейменування домену Tasks → KnowledgeBase

## Goal
Замінити в домені «іменована векторна база» нейминг `Tasks/tasks/task_id` на `KnowledgeBase/knowledge_base/knowledge_base_id`
у коді, БД (таблиця + колонки), HTTP-контракті (`/tasks/*` → `/knowledge_base/*`), повідомленні черги, тестах і документації.
Повний рефактор без зворотної сумісності: старі `/tasks/*` після релізу дають 404. Гілка `tasks_rename`, Jira немає.

## Approach
Слово `task` має два значення, міняємо лише домен.
- **Домен (МІНЯЄМО):** сутність `TaskModel`, таблиця `tasks`, `task_id`, URL `/tasks`, `tasks_count`, тексти помилок.
- **Queue-task (НЕ ЧІПАЄМО):** повідомлення RabbitMQ — `process_task.py`, `task_processing/` (`BaseTask`, `UpsertDocumentTask`,
  `DeleteDocumentTask`), `AVAILABLE_TASKS`, `process_task()`, `send_task_to_queue`, `AMQ_QUEUE={alias}_tasks`, ключ `type`,
  константи `UPSERT_DOCUMENT/DELETE_DOCUMENT`, docstring-и про «queue task».
- **Без глобального sed** (~536 входжень, половина — queue-значення). Робимо покроково, у кожному файлі — вручну/точковими
  заміною символів (IDE rename symbol). Пакет переносимо через `git mv src/apps/tasks src/apps/knowledge_base` (зберігає історію).
- Схема БД змінюється новою міграцією 0005 (`RENAME`, не drop/create — дані зберігаються). Старі міграції 0001–0004
  і 45126ff599ad **не редагуємо** (історія; на них посилається `down_revision`).
- Мапа імен: `TaskModel→KnowledgeBaseModel`, `CreateTaskRequest→CreateKnowledgeBaseRequest`, `ListTasksRequest→ListKnowledgeBasesRequest`,
  `TaskSchema→KnowledgeBaseSchema`, `TasksListSchema→KnowledgeBasesListSchema`, `TASK_NAME_PATTERN/_RE→KNOWLEDGE_BASE_NAME_PATTERN/_RE`,
  `tasks_router→knowledge_base_router`, `get_task_by_name→get_knowledge_base_by_name`, `list_tasks→list_knowledge_bases`,
  `create_task/delete_task→create_knowledge_base/delete_knowledge_base`, `*_task_view→*_knowledge_base_view`,
  `get_documents_for_task→get_documents_for_knowledge_base`, `task_ids→knowledge_base_ids`, relationship `DocumentModel.task→.knowledge_base`,
  `task_webhook_update_route→knowledge_base_webhook_update_route`, теги `"Tasks"→"KnowledgeBase"`.

## Repositories affected

### `/home/monyaw/Desktop/projects/rag` (FastAPI + SQLAlchemy 2 + Alembic)

**Перемістити (`git mv`)**
- `src/apps/tasks/` → `src/apps/knowledge_base/` (`__init__.py`, `models.py`, `sql_service.py`, `docs.py`, `urls.py`)

**Змінити**
- `src/apps/knowledge_base/models.py` — `TaskModel`→`KnowledgeBaseModel`; `__tablename__="knowledge_base"`; PK `task_id`→`knowledge_base_id`;
  `TASK_NAME_*`; `back_populates="knowledge_base"`; ключ `"task_id"` у `to_dict`.
- `src/apps/knowledge_base/sql_service.py` — усі 4 функції, змінні, kwarg `knowledge_base_id=`.
- `src/apps/knowledge_base/docs.py` — класи, поле `task_id`→`knowledge_base_id`, усі description («task» → «knowledge base»), імпорт `TASK_NAME_PATTERN`.
- `src/apps/knowledge_base/urls.py` — роутер, імпорти, 4 роути (`/knowledge_base`, `/knowledge_base/{name}`), тексти помилок
  («Knowledge base '{name}' already exists.», «Knowledge base not found.»), docstring-и, `internal_error(e, "create knowledge base")` тощо.
- `src/app.py` (рядки 11, 26) — імпорт і `include_router(knowledge_base_router)`.
- `src/migrations/env.py` (рядок 13) — `import apps.knowledge_base.models`.
- `src/apps/documents/models.py` — рядки 8–11 (імпорт `KnowledgeBaseModel` + коментар), 26 (`ForeignKey("knowledge_base.knowledge_base_id", ...)`,
  >120 символів → перенести), 36 (relationship), 41 (`to_dict`), 59 (docstring), 69 (`DocumentChunkModel.knowledge_base_id`).
- `src/apps/documents/docs.py` — рядки 10, 58 (`task_id` у відповіді → `knowledge_base_id`, description). **Рядок 27 «queue task» — НЕ чіпати.**
- `src/apps/documents/urls.py` — рядки 18, 23, 29, 38–40, 44, 51, 58, 71, 79–82, 93, 104, 109–114, 121, 129–132: імпорти, 4 роути
  `/knowledge_base/{name}/documents[...]`, змінна, `knowledge_base.knowledge_base_id`, тексти 404. **Рядок 36 «One queue task is published per document» — НЕ чіпати.**
- `src/apps/documents/sql_service.py` — рядки 15, 25, 73–75, 78–80, 83–93 (`task_id`, `get_documents_for_task`, `task_ids`, `joinedload(DocumentModel.task)`).
- `src/apps/documents/validation.py` — рядки 15, 22 (текст «for tasks in 'external' mode» → «for knowledge bases …»).
- `src/apps/documents/vector_search_services/documents_service.py` — рядки 16, 21 (параметр + ключ metadata `knowledge_base_id`).
- `src/apps/documents/vector_search_services/vector_storage_service.py` — рядок 14 (`METADATA_COLUMNS`), 65, 70 (`fetch_document_chunks`, `DocumentChunkModel.knowledge_base_id`).
- `src/apps/search/search_service.py` — рядки 39, 46, 51–63 (`task_filter`, фільтр `{"knowledge_base_id": ...}`), 70, 74, 78.
- `src/apps/search/urls.py` — рядки 8–9, 15 (`/knowledge_base/{name}/search`), 21–22, 25–36, 39 (docstring, 404).
- `src/apps/webhooks/urls.py` — рядки 15–16, 24–27 (`_remove_documents`, `knowledge_base_ids`), 34–64 (`_upsert_document`, `documents_by_knowledge_base`),
  68 (`/knowledge_base/webhook_update`), 74–75, 83, 93–97 (`list_knowledge_bases`, «No knowledge bases bound to collection '…'.»),
  103 (`/knowledge_base/{name}/webhook_update`), 108–132 (`knowledge_base_webhook_update_route`, 404, `"knowledge_base_count"`, `internal_error` label).
  Внутрішні `_remove_documents/_upsert_document` — існуючі приватні імена, перейменовувати лише аргументи (не вводити нових `_`-імен).
- `src/apps/webhooks/docs.py` — рядки 9, 89–92 (description/docstring, «task» → «knowledge base»), 107 (`tasks_count`→`knowledge_base_count`).
  **У рядку 107 description «queue tasks that were published» — queue-значення, лишити слово «queue tasks»**, міняти лише ім'я поля.
- `src/apps/consumer/queue_service.py` — рядки 9, 17: параметр `task_id`→`knowledge_base_id` і ключ тіла повідомлення `"knowledge_base_id"`.
  **Рядки 1, 14, 25 (`send_task_to_queue`) — НЕ чіпати.**
- `src/apps/consumer/task_processing/upsert_document_task.py` — рядки 19 (`self.task_id = body.get("task_id")` → `self.knowledge_base_id = body.get("knowledge_base_id")`),
  40–42 (перевірка + `ValueError("Message has no 'knowledge_base_id'; re-submit the document.")`), 46 (`build_chunks(...)`).
  **Рядки 10, 15, 31, 38–39 (`BaseTask`, `UpsertDocumentTask`, `process_task`) — НЕ чіпати.**
- `src/ingest_faq_xlsx.py` — рядки 1, 3–4, 16, 19 (docstring), 66, 131–133 (`Api.__init__`/`self.task`→`self.knowledge_base`),
  151–157 (`get_task/create_task`→`get_knowledge_base/create_knowledge_base`, URL `/knowledge_base/...`), 160–166 (URL),
  195 (`--task`→`--knowledge-base`), 203 (`--create-task`→`--create-knowledge-base`), 227, 238–242 (текст `SystemExit`, `print`).
- `Makefile` рядки 37–38 — параметр `task=`→`knowledge_base=`, `--task`→`--knowledge-base`, опис.
- `.env.example`, `cicd.yaml`, `docker-compose.yml`, `start.sh`, `docker-entrypoint.sh`, `Jenkinsfile`, `src/config/config.py` — **НЕ чіпати**
  (єдині входження — `AMQ_QUEUE=rag_tasks`/`{PROJECT_ALIAS}_tasks`, це ім'я черги, queue-значення). Доменного `task` там немає — перевірено grep.

**Створити**
- `src/migrations/versions/0005_rename_tasks_to_knowledge_base.py` — див. розділ «Зміни схеми БД».
- `docs/http/knowledge_base.http` — це `git mv docs/http/tasks.http` + правки (рядки 14–46: назви блоків, `POST/GET/DELETE {{host}}/knowledge_base[...]`).

**Документація**
- `README.md` — рядки 9, 37 (дерево `knowledge_base/`), 127 (`knowledge_base.http`), 133–138 (curl), 147–149 (`--knowledge-base`, `--create-knowledge-base`, `knowledge_base=faq`),
  213–223 (таблиця ендпоїнтів). Лише по рядках, де «задача» = домен. **Рядки 116, 186, 194 (`rag_tasks`, `{PROJECT_ALIAS}_tasks`) — НЕ чіпати.**
  В README/overview домен «задача» → «база знань»; «задача в чергу» (queue) — лишається.
- `docs/service-overview.md` — рядки 10, 13, 36, 79, 95, 105, 113–116, 159, 163–169, 181–184 (URL і «задачі/документа»; «окрема задача в чергу» лишити),
  191, 209–210, 231–241 (`knowledge_base_count`, тексти 404), 274, 279–283, 287, 310–311, 374–378 (ключ `knowledge_base_id` у повідомленні), 439–441 (опис міграцій +
  додати 0005), 485–487, 496–497, 501, 515–517. **§5.2 «Конвеєр інгесту (`UpsertDocumentTask`)» і §5.3 (рядки ~356–369: `BaseTask`, `process_task`, `send_task_to_queue`,
  `{PROJECT_ALIAS}_tasks`) — про конвеєр задач черги, НЕ чіпати**; у них міняти тільки ключ `task_id` у повідомленні/метаданих чанка (287, 310–311, 374–378).
- `docs/http/documents.http` (рядки 5, 17, 29, 39, 43), `search.http` (5, 17, 27), `webhooks.http` (5, 27, 38, 58 + коментарі 4, 26, 37, 57) — URL і коментарі.
  У `documents.http:16` «one queue task per document» — лишити.
- `CHANGELOG.md` — новий запис зверху (формат як у наявних, `## <дата> — Перейменування Tasks → KnowledgeBase`):
  - ⚠️ Потрібна дія: (1) **реліз `meestcn-rag-client`** з новими URL/полями; (2) **перенастроїти URL вебхуків CMS** на
    `/knowledge_base/{name}/webhook_update` (і `/knowledge_base/webhook_update`); (3) **дренаж черги перед деплоєм**
    (повідомлення UpsertDocument зі старим `task_id` після деплою падають у `failed` з «re-submit»); (4) міграція `0005`
    (застосується на старті з `RUN_MIGRATIONS=1`); (5) **зворотної сумісності немає** — `/tasks/*` → 404, поле `task_id` у відповідях → `knowledge_base_id`,
    `tasks_count` → `knowledge_base_count`, CLI-прапорці `--task/--create-task` → `--knowledge-base/--create-knowledge-base`, `make ingest-faq task=` → `knowledge_base=`.
  - Старі записи CHANGELOG (рядки 43, 53, 54, 81, 98, 207) — історія, **НЕ редагувати**.

**Тести (`test/`)**
- `test_webhooks.py` (~56) — `Store.tasks`, `task()` helper, `monkeypatch.setattr(urls, "get_task_by_name"/"list_tasks")` → нові імена, `task_ids=`, `task_id`,
  `tasks_count`, `urls.task_webhook_update_route`, назви тестів `test_task_route_*`, коментарі `# --- /tasks/...`.
- `test_schemas.py` (6, 36–59) — `apps.knowledge_base.docs.CreateKnowledgeBaseRequest`, назви тестів.
- `test_search.py` (66, 82, 106) — `filter={"knowledge_base_id": "t-1"}`.
- `test_chunking.py` (5, 9, 18, 25, 29) — ключ metadata `knowledge_base_id`, значення `"task-1"`→`"kb-1"`.
- `test_core.py` (41–43, 49) — ключ `knowledge_base_id` у метаданих; assert «без `knowledge_base_id`» у `format_external`.
  Перевірити `src/apps/search/formatting.py` (не містить `task` за grep, але може відфільтровувати ключ динамічно — переконатись, що тест лишається зеленим).
- `test_consumer.py` (~40) — **розрізняти**:
  - змінити: рядок 11 (`BODY["knowledge_base_id"]`), 70 (`chunks[0].metadata["knowledge_base_id"]`), 174–177 (`test_upsert_task_without_task_id_fails_and_rejects` →
    `..._without_knowledge_base_id_...`, фільтр ключа).
  - **НЕ чіпати (queue-task):** імпорти 7–8, 12–14, `process_body`, `UpsertDocumentTask/DeleteDocumentTask`, `patch.object(..., "process_task")`, локальні змінні `task = UpsertDocumentTask(...)`,
    назви `test_upsert_task_*`, `test_delete_task_*`.
- `test_ingest_faq_xlsx.py`, `test_config_urls.py`, `conftest.py`, `test_settings.py` — входжень `task` за grep **немає**; перевірити лише що зелені (імпорт `ingest_faq_xlsx`).

## Зміни схеми БД
**Потрібні.** Нова міграція `src/migrations/versions/0005_rename_tasks_to_knowledge_base.py`, `revision="0005"`, `down_revision="0004"`
(ланцюг: 0001 → 45126ff599ad → 0003 → 0004 → 0005). Файла 0002 немає — це нормально.
- **Scope:** єдина БД сервісу, `alembic upgrade head` (не Yii2-scopes). Запускається на старті pod-а при `RUN_MIGRATIONS=1`; `env.py` бере advisory lock.
- **Перейменування** (лише `RENAME`, без зміни типів/null/default, дані не рухаються):
  - таблиця `tasks` → `knowledge_base`;
  - колонка `knowledge_base.task_id` → `knowledge_base_id` (PK); `documents.task_id` → `knowledge_base_id`; `document_chunks.task_id` → `knowledge_base_id`;
  - PK-constraint `tasks_pkey` → `knowledge_base_pkey`;
  - FK `documents_task_id_fkey` → `documents_knowledge_base_id_fkey` (FK автоматично слідує за rename таблиці/колонки, змінюємо лише ім'я);
  - індекси: `ix_tasks_name`→`ix_knowledge_base_name` (unique), `ix_tasks_external_id`→`ix_knowledge_base_external_id`,
    `ix_documents_task_id`→`ix_documents_knowledge_base_id`, `ix_document_chunks_task_id`→`ix_document_chunks_knowledge_base_id`.
  Ці імена виведені з міграцій 0001/0003 і SQLAlchemy-конвенції для `index=True`. **Перед написанням звірити з реальною БД** (`\d tasks`, `\d documents`,
  `\d document_chunks` на локальному postgres): імена FK/PK за замовчуванням створює PostgreSQL, а БД на dev/prod могла бути створена не з нуля — якщо ім'я відрізняється,
  використати реальне.
- **Reversibility:** повний `downgrade()` — дзеркальний (усе `RENAME` назад, у зворотному порядку). Чисто оборотна, втрати даних немає.
- **Data backfill: не потрібен.** `PGVectorStore` створюється з `metadata_columns=["doc_id","task_id",...]` (`vector_storage_service.py:14`) — ці ключі лежать у
  **окремих колонках**, а не в JSON `langchain_metadata` (туди потрапляють лише ключі поза `metadata_columns`). Тому `UPDATE ... jsonb` не потрібен.
  Верифікація на локальній БД після підйому (чекає у списку перевірок): `SELECT count(*) FROM document_chunks WHERE langchain_metadata::jsonb ? 'task_id';` → очікується 0.
  Якщо >0 — додати до 0005 окремий крок `UPDATE document_chunks SET langchain_metadata = (langchain_metadata::jsonb - 'task_id') || jsonb_build_object('knowledge_base_id', langchain_metadata::jsonb->'task_id') WHERE langchain_metadata::jsonb ? 'task_id'` (колонка типу JSON, не JSONB — потрібен cast) і зворотний у `downgrade`.
- Міграцію пише агент `db-migration` за цією специфікацією; план її не запускає.

## Implementation steps
1. `git mv src/apps/tasks src/apps/knowledge_base`; переписати `models.py` (клас, `__tablename__`, PK, `to_dict`, константи, `back_populates`).
2. `knowledge_base/sql_service.py` — функції та змінні за мапою.
3. `knowledge_base/docs.py` + `urls.py` — класи, поле `knowledge_base_id`, URL `/knowledge_base*`, тексти помилок, тег. `src/app.py` — імпорт і `include_router`; `migrations/env.py` — імпорт моделі.
4. Залежні модулі: `documents/models.py` (FK, relationship, `DocumentChunkModel`) → `documents/sql_service.py` → `documents/docs.py`, `urls.py`, `validation.py` →
   `vector_search_services/{documents_service,vector_storage_service}.py` (у т.ч. `METADATA_COLUMNS`).
5. `search/{search_service,urls}.py` (фільтр `{"knowledge_base_id": ...}`), `webhooks/{urls,docs}.py` (2 роути, `knowledge_base_count`).
6. `consumer/queue_service.py` (ключ повідомлення) і `consumer/task_processing/upsert_document_task.py` (читання `knowledge_base_id`) — **тільки доменний ключ**, без зміни класів/диспетчера.
   Кроки 4 і 6 мають іти разом: `build_chunks`/`METADATA_COLUMNS`/модель/міграція — це один контракт імен колонок.
7. Міграція `0005` (агент `db-migration`): rename таблиці, колонок, constraint-ів, індексів + `downgrade`.
8. `src/ingest_faq_xlsx.py` (URL, `--knowledge-base`, `--create-knowledge-base`) і `Makefile` (`knowledge_base=`).
9. Документація: `docs/http/` (`git mv tasks.http knowledge_base.http` + правки трьох інших), `README.md`, `docs/service-overview.md`, новий запис у `CHANGELOG.md`.
10. Тести: `test_schemas`, `test_chunking`, `test_core`, `test_search`, `test_webhooks`, `test_consumer` (domain vs queue-task — див. вище).
11. Перевірки (нижче), фінальний grep-критерій, ручний smoke-прогін `.http`.

## Перевірки
```bash
uv run ruff check src test                 # обов'язково (E, F, I, B; line-length 120)
uv run ruff format --check src test        # див. примітку: baseline вже "брудний" (21 файл з 64 переформатувалось би)
uv run pytest test/ -v
# Міграція — запустити МОЖНА: docker доступний, compose піднімає pgvector/pgvector:pg17 + rabbitmq
docker compose up -d postgres
# 1) до правок міграції: БД на 0004 + тестові дані (1 рядок tasks, 1 documents, 1 document_chunks)
(cd src && uv run alembic upgrade 0004)
docker compose exec postgres psql -U rag -d rag -c '\d tasks' -c '\d documents' -c '\d document_chunks'   # реальні імена PK/FK/індексів
# 2) після написання 0005:
(cd src && uv run alembic upgrade head)
docker compose exec postgres psql -U rag -d rag -c '\d knowledge_base' -c '\d documents' -c '\d document_chunks'   # нові імена, дані на місці
(cd src && uv run alembic downgrade -1 && uv run alembic upgrade head)         # roundtrip
```
Додатково: перевірка JSON-ключа (див. «Data backfill»); smoke `POST /knowledge_base` -> `POST .../documents` -> `GET .../documents` -> `POST .../search`
за `docs/http/*.http` (повний цикл потребує `OPENAI_API_KEY`; без нього — створення бази знань і 404/422 гілки). Старі `/tasks` мають повертати 404.
> `ruff format`: у `pyproject.toml` секції форматера нема, Makefile його не викликає (`lint`/`fmt` = `ruff check [--fix]`), а поточний код не відформатований
> (21 з 64 файлів змінив би формат). Тому **не запускати `ruff format` на весь `src test`** — diff роздувається шумом. Допустимо
> `uv run ruff format --diff <змінений файл>` лише щоб звірити свій новий код; застосовувати формат тільки до нових файлів (`0005_*.py`).

## Фінальний grep-критерій
```bash
grep -rniw 'task\|tasks\|task_id' src/ test/ docs/ README.md Makefile CHANGELOG.md --exclude-dir=tasks --exclude-dir=runtime
grep -rniE 'tasks?\b' src/apps test | grep -vi 'queue\|process_task\|send_task_to_queue\|task_processing\|BaseTask\|UpsertDocumentTask\|DeleteDocumentTask\|AVAILABLE_TASKS'
grep -rniE 'задач' README.md docs/service-overview.md docs/http   # вручну: лишаються лише «задача в чергу»/конвеєр
```
(`--exclude-dir=tasks` виключає цей план `docs/tasks/`; `-w` не ловить ідентифікатори з `_`, тому другий grep — доповнення.)
**Очікувані ВИНЯТКИ (мають лишитись):**
- `src/apps/consumer/process_task.py` (файл, `AVAILABLE_TASKS`, `task_type`, `task_processor`, `"Task type unknown"`, `processor_obj.process_task()`);
- `src/apps/consumer/task_processing/**` (`BaseTask`, `process_task`, `"Task was failed."`, `"Task for doc ..."`, docstring-и про execute task), `queue_service.py` (`send_task_to_queue`);
- `src/config/config.py:67`, `.env.example:28`, `cicd.yaml:26`, README 116/186/194, overview 356–369/398 (`AMQ_QUEUE`, `{PROJECT_ALIAS}_tasks`, `rag_tasks`);
- «queue task(s)» у docstring/description: `documents/docs.py:27`, `documents/urls.py:36`, `webhooks/docs.py:107`, `documents.http:16`;
- `test/test_consumer.py` — імпорти/класи/`process_task`/локальні `task = UpsertDocumentTask(...)`/назви `test_upsert_task_*`, `test_delete_task_*`;
- `src/migrations/versions/0001_initial.py`, `45126ff599ad_*`, `0003_*`, `0004_*` (історія — `tasks`, `task_id` лишаються) і нова `0005` (старі імена — у rename);
- `CHANGELOG.md` — старі записи + новий (згадує старі імена); `docs/service-overview.md` §5.2–5.3 (конвеєр задач черги);
- `uv.lock`, `runtime/`, `docs/tasks/knowledge_base_rename.md`.

## Open questions
1. **Повідомлення «в польоті» (рішення розробника).** Варіант A (за замовчуванням): дренаж черги `rag_tasks` перед деплоєм + запис у CHANGELOG, без коду для двох ключів.
   Варіант B: тимчасово `body.get("knowledge_base_id") or body.get("task_id")` у `UpsertDocumentTask` на один реліз. Без дренажу й без B старі UpsertDocument
   не втрачаються тихо: консьюмер ставить документ у `failed` з «Message has no 'knowledge_base_id'; re-submit the document.» + `reject` (поведінка вже є), DeleteDocument не залежить (лише `doc_id`).
2. Назва Makefile-параметра і CLI-прапорців: пропоную `knowledge_base=` / `--knowledge-base` / `--create-knowledge-base` (kebab-case, як інші прапорці скрипта). Підтвердити.
3. Назва таблиці в однині (`knowledge_base`) при множині `documents` — за вказівкою розробника, лишаємо.

## Risks
- **Rolling deploy.** Міграція виконується на старті першого pod-а (`RUN_MIGRATIONS=1`), старі pod-и ще працюють на старому коді: ORM/`PGVectorStore` шукають `tasks`/`task_id`
  і падають (500, помилки консьюмера) до заміни. Розв'язка: короткий downtime / `Recreate`-стратегія для api+consumer на цей реліз; інакше потрібен expand/contract (поза обсягом).
- **Контракт ламається без аліасів:** `meestcn-rag-client`, вебхуки CMS (URL, дві підписки), будь-які зовнішні скрипти. Вебхуки CMS будуть отримувати 404, доки URL не змінено — узгодити час деплою.
- **Колонка `knowledge_base_id` — ім'я в `PGVectorStore.metadata_columns`.** Старий код + нова БД (або навпаки) не працюють разом; `PGVectorStore.create_sync` перевіряє наявність колонок — код і міграція мають релізитись разом.
- **Слепа заміна небезпечна:** легко зламати `process_task`, `BaseTask`, `send_task_to_queue`, `AMQ_QUEUE`. Після кожної групи файлів — `pytest`; фінальний grep з винятками.
- **Імена constraint-ів/індексів** у реальних БД можуть відрізнятись від виведених з міграцій — звірити через `\d` перед `0005`; `RENAME CONSTRAINT` на неіснуюче ім'я валить міграцію (і блокує старт pod-ів).
- `ALTER TABLE ... RENAME` бере короткий ACCESS EXCLUSIVE lock — для малих таблиць непомітно.
- Довгі рядки після розширення імен (`ForeignKey("knowledge_base.knowledge_base_id", ...)`, `docs.py` descriptions) можуть перевищити `line-length = 120` — `ruff check` (E501) це покаже.

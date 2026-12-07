# RAG service - огляд сервісу

## 1. Суть

`rag` - HTTP-сервіс векторного пошуку. Він зберігає документи у вигляді векторів і за текстовим запитом
повертає найрелевантніші **цілі документи**. Індексація синхронна: відповідь приходить, коли документ уже
проіндексований. Моделі локальні (CPU), зовнішніх API-ключів немає.

Центральна сутність - **база знань (knowledge base)**: іменована векторна база. Усі операції адресуються за
іменем бази. Вектори всіх баз лежать в одній таблиці PostgreSQL (`document_chunks`, pgvector); ізоляція -
фільтр за `knowledge_base_id` у кожному пошуку.

## 2. Залежності

| Залежність | Призначення | Конфігурація |
|---|---|---|
| PostgreSQL + pgvector | бази знань, документи (статуси, метадані JSONB) і вектори (`vector(1024)`, cosine); SQLAlchemy 2.0 + psycopg 3, схема через Alembic | `DATABASE_URL` або `DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_PASSWORD`, `DB_NAME` |
| `BAAI/bge-m3` | ембединги чанків і запитів, 1024 виміри, нормалізовані | константа `EMBEDDING_MODEL`; кеш `HF_HOME` |
| `BAAI/bge-reranker-v2-m3` | реранкер (CrossEncoder, логіти -> sigmoid) | константа `RERANKER_MODEL`; `RERANKER_CANDIDATES`, `RERANKER_SCORE_THRESHOLD` |
| Auth | Bearer-токен на бізнес-ендпоінтах, query-токен на `/health`, `/ping` без авторизації | `AUTHORIZATION_TOKEN`, `HEALTH_TOKEN` |
| CMS (Outline/Payload) | джерело вебхуків (необов'язково) | див. 4.4 |

Моделі завантажуються з Hugging Face при першому використанні і живуть у пам'яті процесу (ледачі
синглтони). Повільний перший запит - очікувано.

## 3. Архітектура

Один процес: `src/app.py` - FastAPI-застосунок (`/ping`, `/health`, бази знань, документи, пошук, вебхуки),
запуск через uvicorn на `PORT` (3010), Swagger - `/docs`. Черг, воркерів і фонових потоків немає.

```
src/
  app.py
  rag/ingest.py                 CLI індексації корпусу
  config/config.py              змінні оточення і константи (CHUNK_SIZE=1000, CHUNK_OVERLAP=150)
  sql_services/db.py            engine / Session / Base
  apps/common/                  auth, logger, health, responses, log_events
  apps/knowledge_base/          CRUD баз знань
  apps/documents/               REST, ingest_service, моделі, vector_search_services/
  apps/search/                  search_service, reranker, assembly, formatting
  apps/webhooks/                вебхуки CMS
  migrations/                   Alembic (0001 ... 0006)
```

## 4. Логіка

### 4.1 Індексація (`apps/documents/ingest_service.py`)

Єдиний шлях для REST, вебхуків і CLI:

1. Заголовок: `{title} (v{version}, оновлено {updated}) - {source}` (відсутні частини опускаються).
2. Індексований текст = заголовок + порожній рядок + текст документа; його sha256 зберігається в
   `documents.content_hash`.
3. Документ у статусі `done` з тим самим хешем - no-op (`unchanged: true`). Інакше текст ріжеться на чанки,
   старі вектори документа видаляються, нові додаються, документ стає `done`.
4. Помилка на будь-якому кроці: документ -> `failed` з текстом помилки, виняток піднімається далі (REST/вебхук
   відповідають 500, CLI рахує як помилку і йде далі). Повторна відправка переіндексує `failed`-документ.

Статуси документа: `pending`, `done`, `failed`. Видалення документа каскадно видаляє його чанки.

### 4.2 Пошук (`apps/search/search_service.py`)

1. Вектор запиту -> top-`RERANKER_CANDIDATES` (20) чанків бази знань.
2. Реранкер оцінює пари (запит, чанк); логіт перетворюється на sigmoid (0..1).
3. Відсікаються чанки нижче `score_threshold` (за замовчуванням 0.51); для кожного документа лишається
   найкращий чанк.
4. Для кожного знайденого документа з чанків збирається повний текст (`assembly.py`, з урахуванням overlap).
5. Відповідь: `{"result": "<документи, відсортовані за релевантністю>"}`.

### 4.3 CLI `python -m rag.ingest`

`cd src && python -m rag.ingest <path> --knowledge-base <name>` (псевдонім `--task-name`). Приймає `.md`/`.txt`
(файл або тека рекурсивно). Відносний шлях файлу - `external_id` і `source`, тому повторний запуск
ідемпотентний. Необов'язковий front matter `title`/`version`/`updated`; без нього заголовок - перший `# `
або ім'я файлу. База знань створюється, якщо її нема. Код виходу: 0 / 1 (були помилки) / 2 (шлях).

### 4.4 Вебхуки CMS

`POST /knowledge_base/{name}/webhook_update` (у базу за іменем, колекція будь-яка) і
`POST /knowledge_base/webhook_update` (у всі бази з `external_id` == id колекції). Події `rag.upsert` і
`rag.remove`/`rag.delete`. Upsert викликає `ingest_document` синхронно для кожної бази (метадані: `title`,
`version`, `updated`, `source` = url запису) і відповідає 200 `{"status", "knowledge_base_count"}`; повтор
події - no-op і не рахується. Видалення неіндексованого запису - 404 на маршруті за колекцією і 200 `Nothing to remove.` на маршруті за іменем.
Відхилені вебхуки логуються маркером `RAG_WEBHOOK_REJECTED`.

## 5. API

| Метод | Шлях | Відповідь |
|---|---|---|
| POST | `/knowledge_base` `{name, description?, external_id?}` | 201; 409 якщо ім'я зайняте |
| GET | `/knowledge_base[?external_id=]`, `/knowledge_base/{name}` | 200; 404 |
| DELETE | `/knowledge_base/{name}` | 200 (з документами і чанками) |
| POST | `/knowledge_base/{name}/documents` `{documents: [{external_id, content, metadata?}]}` | 201 `{documents: [{doc_id, status, chunks_count, unchanged}]}`; увесь батч валідується до індексації |
| POST | `/knowledge_base/{name}/documents/{doc_id}` `{content, metadata?}` | 200, те саме поле `unchanged` |
| GET | `/knowledge_base/{name}/documents` | 200 зі статусами |
| DELETE | `/knowledge_base/{name}/documents/{doc_id}` | 200 `{doc_id, deleted: true}` |
| POST | `/knowledge_base/{name}/search` `{query, limit=5, score_threshold=0.51}` | 200 `{result}` |
| POST | `/knowledge_base/{name}/webhook_update`, `/knowledge_base/webhook_update` | 200 |
| GET | `/ping`, `/health?token=` | 200; `/health` перевіряє БД (`SELECT 1`) |

Помилки - `{"error": "..."}` з відповідним кодом (401 без валідного Bearer-токена, 404, 409, 422, 500).

## 6. Схема даних

- `knowledge_base(knowledge_base_id, name unique, description, external_id, created_at)`.
- `documents(doc_id, knowledge_base_id FK, external_id, source, meta JSONB, status, error, chunks_count,
  content_hash, created_at, updated_at)`.
- `document_chunks(... embedding vector(1024), content, metadata JSONB)` - `ON DELETE CASCADE` від `documents`.

Зміна моделі ембедингів = нова розмірність колонки + TRUNCATE чанків + повна переіндексація (шаблон -
міграції `0004` і `0006`).

## 7. Запуск і перевірки

`make up && make run`, `make ingest p=<path> knowledge_base=<name>`, `make test`, `make lint`. Тести не
потребують PostgreSQL і не вантажать моделі (усе замоковано). Пошук і індексація «наживо» потребують
PostgreSQL з pgvector і завантажених моделей.

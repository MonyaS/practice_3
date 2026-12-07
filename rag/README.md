# RAG service

Сервіс зберігає документи у вигляді векторів і за текстовим запитом повертає найрелевантніші **цілі документи**.
Індексація синхронна (відповідь приходить, коли документ уже проіндексований), моделі локальні (CPU), зовнішніх
API-ключів немає.

Центральна сутність - **база знань (knowledge base)**: іменована векторна база (чанки всіх баз лежать в одній
таблиці pgvector, ізоляція - фільтром за `knowledge_base_id`). Усі операції адресуються за іменем бази знань.

Архітектура, API і внутрішня логіка - у [docs/service-overview.md](docs/service-overview.md). Swagger -
`http://localhost:3010/docs` після запуску. Приклади запитів - `docs/http/*.http`.

## Стек

| Компонент | Технологія |
|---|---|
| HTTP API | FastAPI + uvicorn (Bearer-токен `AUTHORIZATION_TOKEN`, `/health?token=`) |
| Основна БД | PostgreSQL 17, SQLAlchemy 2.0 + psycopg 3, Alembic |
| Векторна БД | PostgreSQL + pgvector через `langchain-postgres` (`PGVectorStore`, cosine distance) |
| Ембединги | `BAAI/bge-m3` (1024 виміри, CPU), `langchain-huggingface` |
| Реранкер | `BAAI/bge-reranker-v2-m3` (CPU), `sentence-transformers` CrossEncoder |
| Інструменти | Python 3.11, uv, ruff, pytest, Docker Compose |

## Структура

```
src/
  app.py                      FastAPI-застосунок (роутери, /ping, /health)
  rag/ingest.py               CLI: python -m rag.ingest <path> --knowledge-base <name>
  config/config.py            змінні оточення і константи
  sql_services/db.py          SQLAlchemy engine / Session / Base
  apps/common/                auth, logger, health, формат відповідей
  apps/knowledge_base/        CRUD баз знань
  apps/documents/             REST документів + ingest_service (єдиний шлях індексації)
  apps/search/                vector top-N -> reranker -> збирання цілих документів
  apps/webhooks/              вебхуки CMS (синхронні)
  migrations/                 Alembic
test/                         pytest (БД і моделі замоковані)
```

## Швидкий старт

```bash
cp .env.example .env            # AUTHORIZATION_TOKEN, HEALTH_TOKEN, DATABASE_URL
uv sync --group test
make up                         # PostgreSQL + pgvector
make run                        # alembic upgrade head + API на :3010
```

Моделі (~2.3 ГБ + ~2.3 ГБ) завантажуються з Hugging Face при першому запиті/ingest; кеш - `HF_HOME`.

Усе в Docker: `make build && make app-up` (том `hf_cache` зберігає моделі між запусками).

## Індексація корпусу

```bash
make ingest p=../evals/fixtures/corpus knowledge_base=policies
# або: cd src && python -m rag.ingest <path> --knowledge-base policies
```

Приймає `.md` / `.txt` (файл або тека, рекурсивно). Шлях файлу відносно `<path>` - це `external_id`, тож
повторний запуск ідемпотентний: незмінені файли пропускаються (за sha256 тексту разом із заголовком), змінені
переіндексуються. Необов'язковий front matter (`title`, `version`, `updated`) формує заголовок
`title (v2, оновлено 2025-06-15) - source`, який вписується перед текстом. Код виходу: 0 - ок, 1 - були помилки,
2 - неправильний шлях або немає файлів.

## Основні ендпоінти

| Метод | Шлях | Відповідь |
|---|---|---|
| POST | `/knowledge_base` | 201 |
| GET / DELETE | `/knowledge_base`, `/knowledge_base/{name}` | 200 |
| POST | `/knowledge_base/{name}/documents` | 201, синхронно |
| POST | `/knowledge_base/{name}/documents/{doc_id}` | 200, повторна індексація |
| GET / DELETE | `/knowledge_base/{name}/documents[/{doc_id}]` | 200 |
| POST | `/knowledge_base/{name}/search` | 200 `{"result": "..."}` |
| POST | `/knowledge_base/{name}/webhook_update`, `/knowledge_base/webhook_update` | 200 |
| GET | `/ping`, `/health?token=` | 200 |

## Налаштування

Усі змінні - у `.env.example`. Ключові: `DATABASE_URL`, `AUTHORIZATION_TOKEN`, `HEALTH_TOKEN`,
`RERANKER_CANDIDATES` (20), `RERANKER_SCORE_THRESHOLD` (0.51, sigmoid від логіта реранкера), `HF_HOME`.

## Команди

`make help` - повний список (`install`, `up`, `run`, `migrate`, `migration`, `ingest`, `test`, `lint`, `build`).
Тести (`make test`) не потребують PostgreSQL і завантаження моделей.

## Зміна моделі ембедингів

Розмірність `document_chunks.embedding` прив'язана до моделі (`VECTOR_SIZE`). Зміна моделі - це міграція
(колонка + TRUNCATE чанків) і повна переіндексація; див. `0006`.

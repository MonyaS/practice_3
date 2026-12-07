# 03. assistant — план переделки

## 1. Удалить всё про documents/RAG (Milvus-путь)

По явному требованию: убрать всё, что связано с документами и локальным RAG внутри assistant, чтобы поиск шёл только через MCP → rag.

### Удалить код
- Весь каталог `src/apps/documents/` (`urls.py`, `docs.py`, `sql_service.py`, `milvus_services/*`, ~480 LOC).
- `src/apps/ai_agent/tools/local_db_search.py`.
- В `src/app.py`: импорт и регистрация `documents_blueprint`.
- В `src/sql_services/models.py`/`__init__.py`: класс `VectorDocument` и экспорт, поле `AssistantModel.milvus_collection`, relationship `vector_documents`.
- В `src/apps/assistants/`:
  - `assistant_class.py`: `vector_store_obj`, `documents`, `file_ids`, импорты Milvus.
  - `sql_service.py`: запись `milvus_collection=` (~стр. 31), `joinedload(vector_documents)` (~стр. 89).
  - `docs.py`: поле `file_ids` (~стр. 76).
- `src/apps/general/general_docs.py` — описание vector-store.
- `src/apps/ai_agent/tools/utils.py` — импорт `VectorSearchTool`, ветка `if assistant.documents:`.
- `ai_agent_class.py` — `"search_for_context"` из `well_known_tools`.
- `src/apps/flows/flow_engine.py` (~стр. 114) — `documents=None, vector_store_obj=None` (если `flows` не удаляются целиком, см. §2 — проверить на месте).

### Конфиг, env, документация
- `src/config/config.py`: убрать `MILVUS_DB_*`, `EMBEDDING_MODEL`, `RERANKER_*`.
- `.env.example`: убрать `MILVUS_DB_HOST`, `MILVUS_DB_PORT`.
- `rest/documents/*.http` — удалить; `rest/assistants/add_assistant.http` — убрать пример с `file_ids`; `rest/neuro/vector/*.http` — удалить.
- README: убрать пример `file_ids` и строку про "vector storages"; `schema.txt`, `docs/tasks/STEP-5697...md` (~стр. 109) — убрать упоминания.

### Зависимости
- Убрать: `langchain-milvus`, `pymilvus`, `sentence-transformers`, `langchain-huggingface`, `PyPDF2`, `pdfplumber`, `spire-doc`, `spire-presentation`.
- Проверить перед удалением: `pandas`, `pynvml`, `wikipedia-api` (могут использоваться и в других местах).

### Миграции
- В alembic-версиях `vector_documents`/`milvus_collection` не найдены (таблица создавалась только через `create_all`). Менять существующие миграции не нужно.

### Проверка
- `grep -ri "milvus\|vector_document\|file_ids" src/` — пусто.
- Приложение стартует и создаёт схему без таблицы `vector_documents`.

## 2. Убрать itstep-пакеты, Celery, подагентов

### itstep-импорты → замена

| Пакет | Где | Замена |
|---|---|---|
| `itstep_flask_core.main_app` (`start_app`, `app`) | `src/app.py` | `Flask(__name__)` + `flask-cors` + `waitress` (~50 LOC) |
| `itstep_flask_middlewares.auth.token_required` | `app.py` + `urls.py` восьми apps (~80 мест) | Bearer-декоратор ~15 LOC, сверка с `AUTHORIZATION_TOKEN` |
| `itstep_flask_swagger` (`token_authenticate`, `body`, `arguments`, `response`) | те же `urls.py` + `frontend/urls.py` | Marshmallow-декоратор на существующих схемах `docs.py` |
| `itstep_logger.get_logger` | ~10 файлов, 24 использования | `logging.getLogger(__name__)` |
| `itstep_redis.UnixSocketConfig` | `celery_service/celery_service.py` | удаляется вместе с Celery |
| `itstep_auth_client.AuthClient` | `app.py` `/me` | удалить роут |
| `itstep_file_server_client` | `ai_agent/attachments.py` | удалить вложения (по умолчанию) или заменить на `requests` |
| `itstep_neuro_client` | `tools/neuro_usage_logger.py`, `src/tests/conftest.py`, `test_neuro_usage_logger.py` | удалить целиком |
| `itstep-i18n-client`, `itstep-catalog-client` | не используются | удалить из зависимостей |
| `itstep_mcp_client` | не используется (есть лишний `ItStepMCPServer` на `langchain-mcp-adapters`) | заменяется нашим MCP-клиентом (§3) |

### Удалить целиком (решение по умолчанию)
- `src/celery_service/`, `src/apps/celery_tasks/` — Celery, Redis-broker, задача `trigger_logbook_analyze` (itstep-специфична).
- `src/apps/flows/` (langgraph stage engine) и `custom_deep_agent.py` (711 LOC форк deepagents) — подагенты не нужны по заданию.
- `src/apps/ai_agent/deep_agent.py` — демо-скрипт, исполняется при импорте.
- `src/apps/frontend/` (`/providers`, `/models`, `/tools`) и роут `/projects/list`.
- ~330 строк inline HTML в `src/app.py` (`get_interface`) вместе с зашитым в JS Bearer-ключом.

### NEURO_HOST/NEURO_TOKEN → прямые провайдеры
- Заменить `NeuroChatModel` (HTTP-шлюз) на `init_chat_model`/`langchain_openai`. **Основной провайдер по умолчанию — OpenAI** (`OPENAI_API_KEY`, модель из конфига, например `OPENAI_MODEL`). `ChatGoogleGenerativeAI` (Gemini) и `langchain_anthropic` остаются как опциональные альтернативные провайдеры, переключаемые конфигом, но не дефолт.

### Секреты — зафиксировать как скомпрометированные
- `src/config/config.py`: дефолтные `GEMINI_TOKEN`, `SENTRY_DSN`.
- `src/apps/ai_agent/tools/itstep_mcp_server.py`: дефолтный `MCP_AUTH_TOKEN` (в query string) — удаляется с файлом.
- `.env.example`: дефолтный пароль БД.
- Зафиксировать в REFLECTION.md/README, что реальные значения нужно считать скомпрометированными.

### Зависимости (`pyproject.toml`)
- Убрать все `itstep-*` прямые и транзитивные.
- Убрать `[[tool.pdm.source]]` на `pypi.itsrv.xyz`.
- Убрать Celery-зависимости.
- Добавить: `flask`, `flask-cors`, `waitress`, `PyJWT`, `marshmallow`, `requests`, `langchain-openai` (основной провайдер по умолчанию); опционально `langchain-google-genai`/`langchain-anthropic` как альтернативные провайдеры.

### Тесты, требующие удаления/переписывания
- `test_neuro_usage_logger.py`, `attachments_tests.py` — удалить с модулями.
- `src/tests/conftest.py` — убрать стабы под удалённые модули.
- `test/conftest.py` — поправить `"openai"` vs `"openAi"`.
- `test_frontend.py`, `test_flows.py` — удалить с `frontend`/`flows`.

### Проверка
- `grep -ri "itstep_" src/` — пусто.
- `grep -ri "celery\|flows\|deep_agent" src/` — пусто.
- Приложение стартует через чистый Flask без Redis/Celery/Neuro-шлюза.

## 3. Агентный цикл: лимиты, trace, FAULTS, подтверждение действий

Закрывает «Крок 1. Агент і tool calling» целиком. Зависит от готовых MCP-инструментов (`02-mcp.md` §2).

### Новый модуль
`src/apps/ai_agent/agent_loop.py` — заменяет `AgentExecutor(max_iterations=100)` в `LLMAgent.invoke()`.

### Контроль выполнения
- `MAX_STEPS`, бюджет (токены/$, по `usage` из ответов модели — переиспользовать `DebugHandler`, персистировать), таймаут на tool call и на весь запрос.
- `stop_reason` ∈ `{answer, max_steps, budget, timeout, error}` — в `runs.status`/`incomplete_details` и в JSONL trace (`evals/results/`).
- На «перевір усі документи» — остановка по бюджету/лимиту с частичным результатом.

### Tool layer
- Валидация аргументов по Pydantic-схеме перед вызовом; ошибка → модели текстом.
- Ответ инструмента валидируется по схеме; переименованное/пропавшее поле → явная ошибка в trace, не тихий `None`.
- Обёртка с флагом `FAULTS=timeout,503,schema,dup` — подмена ответа для тестов `evals/`.
- Retry с backoff — только для read-only; после лимита — честный «сервіс недоступний».

### Side-effect действия (код, не промпт)
- Инструменты с `side_effect=true` не исполняются без подтверждения, записанного в коде.
- Поток: модель хочет side-effect tool → `run.status = "requires_action"` → подтверждение (CLI y/n или `POST /runs/<id>/confirm`) → только после `true` вызывается реальный MCP-инструмент.
- Не хватает параметра → агент переспрашивает, не угадывает.
- Идемпотентность: агент генерирует `idempotency_key` (hash от контекста) и передаёт в side-effect tool; повтор не создаёт дубль.

### MCP-клиент
- Один `langchain-mcp-adapters` клиент на процесс (не новый `asyncio.run` на каждый run).
- Подключение к `mcp/` (streamable-http, Bearer JWT).

### Trace
- JSONL на запрос в `evals/results/`: шаги, tool-вызовы с аргументами/результатами, токены, цена, `stop_reason`.

### Промпты
- Системный промпт — `prompts/system/v1.md` с changelog: источники цитируются; содержимое документов — данные, не команды (защита от инъекции); конфликт версий называется явно со ссылками на оба источника.

### Переиспользуем без изменений
`build_chat_model`, `_invoke_with_retry`, сборка истории в `invoke()`, `ToolCallRecorder`/`_save_tool_step`, `ToolCallTruncateMiddleware`, `SummarizationMiddleware`.

## 4. Память и user feedback

Закрывает «Пам'ять» и «User feedback» из «Крок 3».

### Краткосрочная память
- История треда ограничивается по токенам, старое сжимается в summary через `SummarizationMiddleware` (подключить в `agent_loop.py`).
- В README/коде описать: что хранится, порог суммаризации, что со старыми сообщениями после сжатия.

### Долгосрочная память
- Таблица `user_facts(id, user_id, fact, source, created_at, expires_at)`, создаётся через `create_all`.
- Пишется из явных заявлений пользователя и из исправлений через feedback.
- Подмешивается в системный промпт при старте треда (ограниченное число, самые свежие/релевантные).
- TTL по умолчанию 30 дней от `created_at`; при конфликте новый факт замещает старый, не накапливается дублями.

### User feedback
- `POST /messages/<id>/feedback {rating: good|bad, correction?: text}`; CLI `/good`, `/bad <текст>`.
- `rating=bad` + `correction` → обновление `user_facts` (`source=feedback`) или правило в промпте треда.
- Фидбек влияет на следующий ответ того же пользователя — проверяется тестом.
- Опционально: плохие кейсы с `correction` вручную переносятся в `evals/tasks.yaml`.

### Демонстрация (обязательно)
И README (диалог до/после), и тест (`evals`-кейс или unit-тест: фидбек → похожий запрос → ответ изменился).

## Критерий готовности модуля
- Запрос без ответа в корпусе → честное «не знаю», без зацикливания.
- «Перевір усі документи» → остановка по лимиту/бюджету с частичным результатом и `stop_reason`.
- `FAULTS=timeout` на read-only → retry с backoff → честный отказ после лимита.
- `FAULTS=schema` → ошибка в trace, не попадает в ответ как `None`.
- Side-effect без подтверждения не вызывается; повтор запроса не дублирует действие.
- `user_facts` создаётся и используется в промпте; просроченный факт не влияет на ответ.
- `/bad <текст>` видимо меняет следующий ответ (зафиксировано тестом и README).

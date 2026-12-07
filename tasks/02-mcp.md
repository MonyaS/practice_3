# 02. mcp — план переделки

## 1. Убрать company-пакеты и всё лишнее

### Удалить
- Company-инструменты из `tools/`, кроме `abstract_tool.py` и шести оставляемых на моках (`calculate_chargeable_weight`, `get_all_buyout_websites`, `get_order_information`, `get_user_balance`, `get_packages_list`, `search_in_knowledge_base` — см. §2). Остальные ~22 (всё, что использует `category_search_client`, `meestcn_*`, и не входит в этот список) удаляются целиком.
- `tools/tickets.py`, `configs/tickets.py`.
- Все 14 файлов `resources/*` (`currencies.py`, `delivery_countries.py`, `warehouses.py` и т.д.).
- `configs/clients_connections.py` — только company-клиенты (`cab_client`, `category_search_client`, `meestcn_*`). Клиент на `rag/` из этого файла **не удаляется**, а переезжает в свой модуль — см. §2 про `search_in_knowledge_base`.
- `ca/` (оба CA-сертификата).
- `Jenkinsfile`, `.gitlab-ci.yml`, `cicd.yaml`.
- `docker-compose.yml` (требует `PIP_EXTRA_INDEX_URL` и внешнюю `backend-network`).
- `logs/mcp_chatbot.log` (1MB, с company-URL внутри).
- `validate_env.py` (требует `MEEST_CAB_API`, проверяет несуществующий файл, хардкоженый timestamp).
- `scripts/setup-pyenv.sh`, `scripts/check-env.sh`, pyenv-логика в `scripts/start.sh`.
- `tests/test_tracking.py` (импортирует удалённые функции и фикстуры).

### КРИТИЧНО — секреты
- **`.env` этого модуля содержит боевой `RAG_API_KEY` и `PIP_EXTRA_INDEX_URL` с embedded GitLab PAT-токеном.** Не копировать, не коммитить. Рекомендация: отозвать этот токен.
- Новый `.env.example` без company-дефолтов (`MCP_ISSUER_URL` сейчас дефолтится на `https://cab.meest.cn`).

### Зависимости
- Убрать: `meestcn-rag-client`, `meestcn-category-search-client`, `meestcn-cab-client`.
- Оставить: `mcp`, `fastapi`, `httpx`, `python-dotenv`, `uvicorn`, `psutil`, `pyjwt`, `pydantic`, dev-инструменты.

### Конфиг (`config.py`)
- Убрать `MEEST_CAB_API`, `CATEGORY_SEARCH_API`, `RAG_API`, `RAG_API_KEY` (старые) и их проверки в `validate_config()`.
- Оставить/добавить: `MCP_SERVER_NAME`, `MCP_HOST`, `MCP_PORT`, `LOG_LEVEL`, `LOG_TO_FILE`, ключ для JWT-секрета, `RAG_BASE_URL` (внутренний адрес `rag/`) и `MCP_RAG_TASK_NAME` (какой `task_name` в `rag/` опрашивает `search_in_knowledge_base`, см. §2).

### Dockerfile
- `registry2.mcn.lan/python:3.12-slim` → `python:3.12-slim`.
- Убрать COPY CA-сертификатов, `update-ca-certificates`, netrc secret mount, `PIP_CERT`. Non-root user — оставить.

## 2. Инструменты — тот же набор, что видит пользователь сегодня, но на моках

Меняем концепцию: вместо нейтрального generic-набора показываем **тот же бот**, что сейчас работает через mcp, — ту же форму ответа, те же tool-name/схемы/описания, — но без единого реального клиента и без реальных бизнес-данных. Из ~28 текущих company-инструментов (§1 «Удалить») оставляем именно эти шесть:

| Инструмент | Сейчас (реальный backend, удаляется) | Станет (мок) |
|---|---|---|
| `calculate_chargeable_weight` | чистая математика, клиента нет | без изменений — уже самодостаточный, мок не нужен |
| `get_all_buyout_websites` | `resources/websites_buyout_info.WebsitesBuyoutManager.get_all()` | статический список в `mcp/mocks/buyout_websites.py` |
| `get_order_information` | оркестратор трёх реальных клиентов: `get_package_status` + `get_product_order_status` + `GetBuyoutRequestStatusServices` | одна функция `mcp/mocks/orders.find(track_number)` по фикстурной таблице треков — несколько примеров (посилка/замовлення/викуп), чтобы сохранить демонстрацию «перевіряє кілька джерел по черзі» и текст «не знайдено» |
| `get_user_balance` | `meestcn_cab_client` (`cab_client.get_user_balances_async`) + `resources/currencies.currency_manager` | `mcp/mocks/balances.get(sub)` — баланс по `sub` з JWT, валюта — статичний словник кодів |
| `get_packages_list` | `meestcn_cab_client` (`cab_client.get_shipment_list_async`) + `resources/packages.PackageInfoManager` + `resources/shipment_statuses.ShipmentStatusManager` | `mcp/mocks/packages.list_for(sub, status_filter, country_name, limit)` — та же фильтрация (`STATUSES_MAPPING` и т.д.), что сейчас в коде тула, просто над мок-списком вместо API-ответа |
| `search_in_knowledge_base` | `meestcn_rag_client` | **не мок** — реальный HTTP в новый `rag/`, см. отдельный раздел ниже (не трогается этим пунктом) |

Все остальные ~22 company-инструмента (`get_buyout_commission`, `get_tariff_level_progress`, `search_category`, `tickets` и т.д.) удаляются полностью по §1 — не переносятся даже как моки.

### Моки — где живут и как подключаются
- Новый модуль `mcp/mocks/` — один файл на тул (`buyout_websites.py`, `orders.py`, `balances.py`, `packages.py`), каждый — просто Python-словарь/список + функция-геттер, без БД и файлового I/O по умолчанию.
- `balances`/`packages` ключуются по `sub` из JWT (`get_access_token().token` остаётся — реальная JWT-проверка не меняется, §3; меняется только то, откуда под этим `sub` берутся данные). Это сохраняет ownership-check: чужой `sub` не видит баланс/посилки другого пользователя — без настоящего бэкенда.
- Для прогона `evals/` те же моки можно переопределить через `MCP_DATA_SOURCE=evals/fixtures/mcp_data.json` (`os.getenv`, без доп. зависимостей) — тестовые данные не маскируются под продуктовые.

### Что убирается вместе с реальными клиентами
- `get_order_information`: `tools/get_package_status.py`, `tools/get_product_order_list.py`, `tools/get_buyout_request_status.py` удаляются — три реальных проверки схлопываются в одну мок-функцию с тем же порядком попыток.
- `get_user_balance`/`get_packages_list`: `configs/clients_connections.cab_client`, `meestcn_cab_client` — больше нигде не импортируются (пакет уже убирается целиком по §1).
- `get_all_buyout_websites`: `resources/websites_buyout_info.py` не восстанавливается — список сайтов копируется в мок как статичные данные.

### Правила реализации
- Класс/`name`/Pydantic input-схема/docstring каждого из шести тулов переносим как есть — меняется только тело `run_tool` (вызов мока вместо реального клиента) и импорты.
- `get_access_token()` (JWT) остаётся везде, где был — поведение по §3 (фильтрация по `sub`) не меняется, меняется только источник данных под этим `sub`.
- Role-gated действие (`role == admin`) и side-effect с подтверждением/идемпотентностью из прежнего generic-набора не переносим — среди этих шести тулов ни одного side-effect/admin-инструмента нет; `task.md` требует только ≥1 инструмент через MCP и ограничение доступа (без SQL/shell/произвольных файлов), это условие выполняется мок-слоем.

### `search_in_knowledge_base` — не переписываем, оставляем как есть, перенаправляем на новый `rag/`
Это единственный инструмент, который **не создаётся с нуля** по generic-набору ниже — переносим существующий `tools/search_in_knowledge_base.py` (класс `VectorSearch`, tool-name `search_in_knowledge_base`) практически без изменений: тот же класс, тот же `VectorSearchInput`, тот же стиль docstring/description. Меняется только backend вызова:
- Вместо `meestcn_rag_client.SearchRequest` + `configs.clients_connections.search_engine` — прямой HTTP-вызов нового `rag/` (`POST /tasks/<task_name>/search`, см. `01-rag.md` §4–5). Новый тонкий клиент — `httpx`, без company-пакета.
- `rerank: bool | None` — убрать из `VectorSearchInput`: новый `rag/` всегда реранкает, параметра-переключателя у него больше нет (`01-rag.md` §5).
- `score_threshold` и `limit` — оставляем как были, маппятся 1:1 в тело запроса к `rag/`.
- `task_name="meest_cn_ai_bot"` — хардкод убрать, значение берём из конфига (`MCP_RAG_TASK_NAME` в `.env`), раз продукт теперь доменно-нейтральный (см. §1 `config.py`).
- Возврат — `result` из ответа `rag/` отдаём как есть, одной строкой (`01-rag.md` §5: единый текст с заголовками title/version/updated/source внутри чанков) — тул не парсит и не пересобирает ответ.
- Описание инструмента (docstring) депроприетаризируем (убираем «Meest China», оставляем смысл: семантический поиск по базе знаний, фолбэк перед ответом из памяти) и переносим в `prompts/tools/search_in_knowledge_base.md` по общему правилу версионирования (см. ниже).

### Описания инструментов (версионирование)
- Текст `description` каждого инструмента переносим в `prompts/tools/<tool_name>.md` с `version:` и `changelog`.
- `server.py` при регистрации читает файл и подставляет содержимое как `description`.

### Регистрация
- `tools/__init__.py` — экспортировать новые классы.
- `server.py` — заменить старый `tools_new` список новым.

## 3. Безопасность, права, сценарий отказа 403

### JWT (`auth.py`)
- Сейчас `JWTVerifier` декодирует с `verify_signature=False` — исправить на реальную проверку подписи (HS256, секрет `MCP_JWT_SECRET` из `.env`) и проверку `exp`.
- Claims: `sub` (id пользователя). `role` не нужен — среди шести оставленных тулов (§2) нет ни одного admin-only/role-gated инструмента.
- `MCP_ISSUER_URL` — убрать company-дефолт.

### Ограничения доступа
- Никакого произвольного SQL, shell, чтения произвольных файлов — только геттеры над мок-данными (`mcp/mocks/*`, §2), white-list полей/операций.
- `get_user_balance`/`get_packages_list` — читают по `sub` из токена (`get_access_token().token`), не из параметра запроса; тулы не принимают `user_id`/`sub` аргументом.
- Валидация аргументов через Pydantic — уже есть в переносимых тулах (`Literal` на `package_status_filter`/`country_name`/`language`, `gt=0` на размеры в `calculate_chargeable_weight`).

### `/metrics`, `/info`
- Либо под auth, либо без чувствительных данных. Бинд — `127.0.0.1` по умолчанию в dev.

### Тесты (`tests/`)
- `test_auth.py` — проверка подписи, `exp`, `sub`.
- `test_abstract_tool.py` — переписать стабы на `run_tool` (сейчас используют несуществующий `run()`).
- Новые тесты на мок-тулы (§2): `get_user_balance`/`get_packages_list` под разными `sub` возвращают разные (не пересекающиеся) мок-данные; `get_order_information` находит фикстурные треки всех трёх типов (посилка/замовлення/викуп) и возвращает «не знайдено» для неизвестного трек-номера.

## Критерий готовности модуля
- Нет импортов `meestcn_*`, нет `ca/`, нет CI-файлов компании, нет company-хостов в коде/конфиге по умолчанию.
- В продукте нет зашитых реальных бизнес-данных — только `mcp/mocks/*` (§2) и опциональные тестовые fixtures для evals (`evals/fixtures/mcp_data.json`).
- Каждый инструмент имеет Pydantic-схему и описание из `prompts/tools/`.
- Подделанный/просроченный JWT отклоняется (401), без обращения к мокам.
- Остаются ровно шесть инструментов (§2): `calculate_chargeable_weight`, `get_all_buyout_websites`, `get_order_information`, `get_user_balance`, `search_in_knowledge_base`, `get_packages_list` — все остальные company-тулы удалены.

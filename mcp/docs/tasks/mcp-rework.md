# feat: mcp — переробка на 6 мок-інструментів без company-залежностей

Джерело істини: `../tasks/02-mcp.md` (практика 3). Jira немає (Jira MCP недоступний, задачу описано вручну).
Проект: `/home/monyaw/Desktop/courses_ai/practice_3/mcp` — НЕ git-репозиторій, `AGENTS.md`/`CLAUDE.md` немає.

## Goal
Перетворити MCP-сервер на самодостатній: рівно 6 інструментів (5 на мок-даних у `mcp/mocks/*`, 1 — реальний HTTP у новий `rag/`), БЕЗ авторизації (auth видалено повністю; `get_user_balance`/`get_packages_list` читають фіксований demo-`sub`), опис кожного тулу в `prompts/tools/*.md` з версією, жодних `meestcn_*`, company-хостів, CA, CI та боєвих секретів. Критерій готовності — розділ «Чекліст».

## Реальний патерн проекту (з коду)
Не Flask-стек itstep. Плаский MCP-сервер: `mcp==2.1.1` (`MCPServer`, `streamable-http`, `custom_route`), `httpx`, `pydantic`, `psutil`, `python-dotenv`. Модулі в корені (`server.py`, `auth.py`, `config.py`, `logger.py`, `performance.py`, `utils.py`), тули — класи від `AbstractTool` з `@monitor_async_performance @catch_tool_errors async def run_tool(self, args: <PydanticModel>)`; `flatten_tool_args` у `server.py` розгортає поля моделі в параметри тулу. Імпорти — від кореня mcp/ (`from tools...`, `from config...`), тому тести запускаються з `mcp/` (`python -m pytest`).

## Approach
- **Мінімум нового коду.** Тіло `run_tool` змінюється лише там, де був клієнт; клас/`name`/Pydantic-схема/емодзі-шаблони відповіді лишаються (це вимога 02-mcp §2). Мок = Python-словник + геттер, без БД; I/O лише коли задано `MCP_DATA_SOURCE`.
- **Дані/шаблони спершу копіюємо, потім видаляємо** (`resources/websites_buyout_info.py`, `get_package_status.py`, `get_product_order_list.py`, `get_buyout_request_status.py`) — тому створення `mocks/` і `prompts/` іде ДО чистки.
- **Авторизації немає взагалі** (рішення розробника): `auth.py` видаляється, `MCPServer(...)` створюється без `token_verifier`/`auth`, `get_access_token()` ніде не викликається. Реальні імпорти перевірено: `auth` імпортують лише `server.py` і `tests/test_auth.py`; `get_access_token` у 6 лишаємих тулах — лише `get_order_information`, `get_user_balance`, `get_packages_list` (усі переписуються) — тому шим не потрібен.
- **Ідентичність — фіксований демо-`sub`:** константа `DEMO_USER_SUB = "demo-user-1"` в `mocks/__init__.py`; `get_user_balance`/`get_packages_list` завжди читають її, `user_id`/`sub` від клієнта не приймають (правило §3 02-mcp.md лишається). У фікстурах `balances`/`packages` лишаємо ≥2 sub (`demo-user-1` + «чужий»), щоб показувати, що тул не віддає чужі дані.
- **`prompts/tools/` лежить усередині `mcp/`** (не в корені репо) — щоб Docker-контекст `mcp/` був самодостатнім (див. Open questions №2).

## Розбіжності 02-mcp.md ↔ реальний код
| № | Що в плані | Реальність | Рішення |
|---|---|---|---|
| 1 | «Решта ~22 тули» | У `tools/` 31 файл (без `__init__`/`abstract_tool`): 28 зареєстрованих + 3 не зареєстровані допоміжні (`tickets.py`, `get_package_status.py`, `order_photos.py`) | Лишаємо 6, видаляємо 25 файлів. `order_photos.py` у плані не названо |
| 2 | Усі файли з §1 існують? | Так: `ca/` (RootCA-MCN.crt, SubCA-MCN.cer), `Jenkinsfile`, `.gitlab-ci.yml`, `cicd.yaml`, `docker-compose.yml`, `logs/mcp_chatbot.log`, `validate_env.py`, `scripts/{setup-pyenv,check-env}.sh`, `tests/test_tracking.py`, `configs/tickets.py`, 14 `resources/*` + `__init__` | Відсутніх імен немає |
| 3 | Не згадано в плані, але містить company | `README.md`, `docs/MCP_ChatBot_Overview.md`, `Makefile` («Meest China», pyenv, `docker-compose`), `.gitignore` (рядок `ca/bundle.pem`), `.env.example`, `requirements.txt` (`--extra-index-url gitlab.mcn.lan`, 3 пакети `meestcn-*`), `tests/conftest.py` (патчить неіснуючий `clients.meest_cab...`), `server.py` (клас `MeestChatBotServer`) | Додано в списки нижче |
| 4 | `.dockerignore` | Немає. `Dockerfile` робить `COPY . .` → `.env` з боєвими секретами потрапив би в образ | Створити `.dockerignore` |
| 5 | `pyjwt` «оставить» | Рішення змінено: auth прибрано — `pyjwt` не потрібен | НЕ додавати в `.in` (лишається лише транзитивно через `mcp`, якщо SDK його тягне) |
| 6 | `LOG_TO_FILE` у конфіг | Зараз читається напряму в `logger.py` (`os.getenv`, дефолт `true`) | Перенести в `config.py`, дефолт `false` |
| 7 | `get_access_token().token` «остаётся» / JWT-перевірка §3 | Рішення розробника: авторизацію прибрано повністю | `get_access_token()` не викликається; `sub` = константа `DEMO_USER_SUB` |
| 8 | `list_for(sub, status_filter, country_name, limit)` у моку + «тіло run_tool міняється мінімально» | Суперечність: фільтрація (`STATUSES_MAPPING`, правила статусів 23/24/34, країна) зараз у тулі, а API приймав лише `limit` | Мок `list_for(sub, limit)` повертає «сирі» елементи (межа API), фільтрація лишається в `GetPackageListServices` (там і `STATUSES_MAPPING`) |
| 9 | Хто використовує `utils.py` | Після чистки: `format_error_response` (`abstract_tool`), `safe_get_nested_value` (тільки `get_packages_list` + `resources/packages`), `format_date` — ніхто | Лишити `format_error_response`, решту прибрати |
| 10 | `exceptions.py` | Імпортують лише видалювані `tickets.py`, `get_package_status.py`, `get_buyout_request_*`, `test_tracking.py` | Видалити |
| 11 | `performance.py`, `logger.py` | `performance` — `abstract_tool`, `/info`, `/metrics`; `logger` — скрізь | Лишити як є (logger — тільки правка `LOG_TO_FILE`) |
| 12 | Контракт `rag` (01-rag.md §4–5: `POST /tasks/<name>/search`, `{query, limit, score_threshold?, expand_context}`) | Реальний `rag/` зараз: FastAPI, `POST /knowledge_base/{name}/search`, тіло `{query, limit, rerank=true, score_threshold}` (`extra="ignore"`, `score_threshold: float` не nullable), відповідь `{"result": str}` (internal-режим) або `{"results": [...]}` (external), auth — `Authorization: Bearer <AUTHORIZATION_TOKEN>`, порт 3010, 404 якщо KB не знайдено | Рішення розробника: шлях лишаємо реальний — константа `RAG_SEARCH_PATH = "/knowledge_base/{name}/search"` в `rag_client.py`, `{name}` = `MCP_RAG_TASK_NAME` (НЕ `/tasks/<name>/search` з 01-rag.md). Поля `None` з тіла ВИКИДАТИ (інакше 422); `rerank` не слати |
| 13 | Токен до rag | `search_view` у `rag/src/apps/search/urls.py` має `dependencies=[Depends(auth.token_required)]`; формат у `rag/docs/http/search.http` і `rag/src/ingest_faq_xlsx.py` — `Authorization: Bearer <AUTHORIZATION_TOKEN>`. У спеці токена немає (`RAG_API_KEY` там «старый» і видаляється) | Рішення розробника: СТАТИЧНИЙ токен до rag лишається, нова змінна `RAG_API_TOKEN` (значення розробник сам пише в `.env`; в `.env.example` — порожній плейсхолдер). Це лише вихідний запит mcp → rag; авторизація клієнтів mcp (JWT) прибрана повністю |
| 14 | `tests/test_abstract_tool.py`: «стаби на неіснуючий `run()`» | Так, але й після заміни на `run_tool` декоратори базового методу НЕ діють на override — стаби мають самі вішати `@monitor_async_performance @catch_tool_errors`, як справжні тули | Враховано в тестах |
| 15 | `tests/test_utils.py` | Уже падає: перевіряє `"traceback"`, а в `format_error_response` він закоментований | Лишити тест лише на `format_error_response` без traceback |
| 16 | `tests/test_auth.py` | Тестує `JWTVerifier` | Видалити повністю (auth немає) |
| 17 | Описи тулів | `get_user_balance`/`get_order_information` посилаються на видалені `get_tariff_level_progress`, `calculate_delivery_price` | У `prompts/tools/*.md` прибрати ці посилання (модель не має кликати неіснуючі тули) |
| 18 | `/metrics`, `/info`, `/health` | Віддають ім'я сервера, версію, список тулів, метрики викликів, psutil-метрики хоста; company-URL/секретів у відповідях немає | Без auth і без змін логіки; dev-бінд `127.0.0.1`. Лише переконатись, що в `/info` немає company-даних (ім'я береться з `MCP_SERVER_NAME`) |
| 19 | Порт | `config.py` → 8003, `.env.example` → 8000 | Єдиний 8003 |

## Repositories affected

### `/home/monyaw/Desktop/courses_ai/practice_3/mcp/` (Python, MCP server)

**Видалити (файли/теки):**
- `tools/` (25 файлів): `get_currency_exchange_rate`, `tickets`, `get_buyout_request_status`, `check_website_collaboration`, `calculate_tax_for_direct_price`, `calculate_delivery_price`, `get_user_id`, `get_warehouse_addresses`, `get_package_services`, `handle_non_conformity`, `get_user_promocodes`, `get_parcel_price_breakdown`, `get_buyout_commission`, `get_order_photos`, `get_shipped_weight`, `calculate_product_orders_weight`, `get_unpaid_packages`, `order_photos`, `get_product_order_list`, `search_category`, `get_tariff_level_progress`, `get_package_status`, `get_buyout_request_list`, `get_applied_services`, `get_countries_delivery_options_and_terms` (`.py`)
- `resources/` (вся тека, 15 файлів), `configs/` (вся тека: `clients_connections.py`, `tickets.py`, `__init__.py` — клієнт rag переїжджає в `rag_client.py`)
- `auth.py` (імпортується лише з `server.py` і `tests/test_auth.py`), `ca/`, `Jenkinsfile`, `.gitlab-ci.yml`, `cicd.yaml`, `docker-compose.yml`, `validate_env.py`, `exceptions.py`
- `logs/mcp_chatbot.log`, `scripts/setup-pyenv.sh`, `scripts/check-env.sh`
- `tests/test_tracking.py`, `tests/test_auth.py`
- `docs/MCP_ChatBot_Overview.md` (описує CAB/28 тулів — повністю застарів; суть переходить у короткий README)

**Створити:**
- `mocks/__init__.py` — `DEMO_USER_SUB = "demo-user-1"` (єдине джерело «поточного користувача» для тулів) і `override(key, default)`: якщо задано `MCP_DATA_SOURCE` — читає JSON (кешується за шляхом), бере ключ, інакше `default`; ключі: `buyout_websites`, `orders`, `balances`, `packages`
- `mocks/buyout_websites.py` — `WEBSITES` (name, country; лише активні 16 з `WebsitesBuyoutManager.get_all()`, БЕЗ `meest.cn` посилань) + `get_all()`
- `mocks/orders.py` — `find(track_number) -> dict | None`; фікстури трьох типів: посилка (`MGRMY…`, з вкладеним трек-номером товару), товарне замовлення (числовий/`JT…`), викуп (`ORD-…`/`PC-…`); порядок пошуку: посилка → товар у посилці → товарне замовлення → викуп; невідомий → `None`
- `mocks/balances.py` — `BALANCES: dict[sub, list[{currency, value, debt, stat_info}]]`, `CURRENCY_NAMES` (статичний словник кодів), `get(sub) -> list | None`
- `mocks/packages.py` — `PACKAGES: dict[sub, list[CAB-подібних елементів]]` (`trackNumber`, `status.{id,name}`, `sendingDate`, `packages[0].warehouse.country.name`), `list_for(sub, limit) -> list`; ≥2 sub з НЕ перетинними треками, покрито статуси 5/6/13/22/23(з і без `sendingDate`)/24/27/34 і країни China/Korea/Japan
- `rag_client.py` — `async search(query, limit, score_threshold) -> str`: `httpx.AsyncClient(base_url=RAG_BASE_URL, headers={"Authorization": f"Bearer {RAG_API_TOKEN}"}, timeout=RAG_TIMEOUT)` (формат `Bearer <token>` — як у `search.http`/ingest-скрипті rag; `Depends(auth.token_required)`), `POST` на `RAG_SEARCH_PATH.format(name=config.MCP_RAG_TASK_NAME)` (`/knowledge_base/{name}/search`), тіло без `None`-полів, `raise_for_status()`, повертає `json()["result"]` як є
- `prompts/tools/{calculate_chargeable_weight,get_all_buyout_websites,get_order_information,get_user_balance,get_packages_list,search_in_knowledge_base}.md` — front-matter `version: 1.0.0` + `changelog:` (список), далі текст description (без company-згадок і без посилань на видалені тули)
- `.dockerignore` — `.env`, `logs/`, `__pycache__/`, `tests/`, `docs/`, `.git`
- `pytest.ini` — `pythonpath = .`, `testpaths = tests` (щоб `pytest mcp/` працював з кореня репо)
- `tests/test_mock_tools.py`, `tests/test_prompts.py`

**Змінити:**
- `config.py` — прибрати `MEEST_CAB_API_URL`, `CATEGORY_SEARCH_API_URL`, `RAG_API_URL`, `RAG_API_KEY` і їх перевірки. Додати: `RAG_BASE_URL` (дефолт `http://127.0.0.1:3010`), `RAG_API_TOKEN` (без дефолту, статичний токен до rag), `RAG_TIMEOUT` (дефолт 60), `MCP_RAG_TASK_NAME` (без дефолту), `LOG_TO_FILE`. Змінити дефолти: `MCP_SERVER_NAME` → нейтральне (`agent_mcp`), `MCP_HOST` → `127.0.0.1`; `MCP_ISSUER_URL` прибрати повністю (разом з `AuthSettings`). `validate_config()`: `MCP_RAG_TASK_NAME` і `RAG_API_TOKEN` непорожні
- `.env.example` — переписати без company-значень: `MCP_SERVER_NAME`, `MCP_HOST`, `MCP_PORT=8003`, `RAG_BASE_URL`, `RAG_API_TOKEN=` (порожній плейсхолдер + коментар «задається окремо в .env, не комітити»), `MCP_RAG_TASK_NAME=`, `LOG_LEVEL`, `LOG_TO_FILE=false`, `MCP_DATA_SOURCE=` (опційно). Без `PIP_EXTRA_INDEX_URL`
- `logger.py` — `LOG_TO_FILE` із `config`
- `utils.py` — лишити тільки `format_error_response`
- `tools/__init__.py` — експорт 6 класів
- `tools/abstract_tool.py` — додати `load_description(tool_name) -> str` (читає `prompts/tools/<name>.md`, відрізає front-matter між `---`, `FileNotFoundError` якщо файлу нема); прибрати `description: str` з базового класу
- `tools/calculate_chargeable_weight.py` — прибрати class-атрибут `description` (текст → prompts); логіка без змін
- `tools/get_all_buyout_websites.py` — `WebsitesBuyoutManager.get_all()` → `mocks.buyout_websites.get_all()`; атрибути `.country/.name` → ключі словника; футер без `meest.cn`/`meest-shop.com`; решта (групування, сортування, лічильник) без змін
- `tools/get_order_information.py` — імпорти: прибрати `get_access_token` (`user_token` не потрібен), `get_package_status`, `get_product_order_status`, `GetBuyoutRequestStatus*`, `traceback`, `utils`; тіло: одне `mocks.orders.find(args.track_number)` замість циклу з 4 перевірок; форматування — три шаблони (посилка / товарне замовлення / викуп), СКОПІЙОВАНІ з `get_package_status`/`get_product_order_status`/`get_buyout_request_status` до їх видалення, заповнені з фікстури; «не знайдено» — консолідоване повідомлення без `meest.cn` і «Міст Чайна»; `NOT_FOUND` лишається текстом із «не знайдено» (на нього покладаються тести)
- `tools/get_user_balance.py` — імпорти: прибрати `get_access_token`, `meestcn_cab_client`, `cab_client`, `currency_manager`; `from mocks import DEMO_USER_SUB`; `mocks.balances.get(DEMO_USER_SUB)`; нема → `"❌ Інформація про баланс недоступна."` (як зараз); валюта = `CURRENCY_NAMES[code]`; `debt < 0` логіка та шаблон без змін; `language` лишається в схемі (мок одномовний)
- `tools/get_packages_list.py` — імпорти: прибрати `get_access_token`, `meestcn_cab_client`, `cab_client`, `PackageInfoManager`, `ShipmentStatusManager`, `safe_get_nested_value`; `items = mocks.packages.list_for(DEMO_USER_SUB, args.limit)`; `STATUSES_MAPPING` і фільтри (статус, 23/24/34 + `sendingDate`, країна) лишаються; хелпери `resources/*` замінити двома константами-словниками (`COUNTRY_UK`: China/Korea/Japan/In Warehouse → укр.; `STATUS_UK`: 5 ключів фільтра → укр.) та прямим `.get` по вкладених dict; fallback країни за префіксом трека прибрати (у фікстурах склад задано завжди)
- `tools/search_in_knowledge_base.py` — клас `VectorSearch`/name/`VectorSearchInput` лишаються; прибрати поле `rerank` і імпорти `meestcn_rag_client`/`search_engine`; приклад «Good» у `query` позбавити «Meest China»; тіло: `return await rag_client.search(args.query, args.limit, args.score_threshold)` (`task_name` береться з `config.MCP_RAG_TASK_NAME` усередині клієнта)
- `server.py` — клас `MeestChatBotServer` → `ChatBotServer` (без company-імен, docstring), 28 імпортів → 6, `tools_new` → список із 6; `description=load_description(tool_cls.name)`; прибрати `from auth import ...` і `token_verifier=`/`auth=` у `MCPServer(...)` (за поточним кодом це іменовані аргументи, тож мають бути опційні — звірити з SDK 2.1.1 при реалізації); `/health`, `/info`, `/metrics` — без auth і без змін логіки
- `requirements.in` — прибрати `meestcn-*` і коментар про приватний індекс; додати `pydantic` (використовується напряму). `pyjwt` НЕ додавати
- `requirements.txt` — перегенерувати `pip-compile --strip-extras requirements.in` (без `--extra-index-url`, без `meestcn-*`, без залежностей, що тягнули лише вони)
- `Dockerfile` — `FROM python:3.12-slim` (прибрати `ARG BASE_IMAGE=registry2.mcn.lan/...`); прибрати COPY CA, `update-ca-certificates`, `openssl verify`, `ARG PIP_EXTRA_INDEX_URL`, `PIP_CERT`, `--mount=type=secret,id=netrc`, `ln -s … certifi`; apt-шар (`gcc curl`) прибрати, якщо збірка проходить на wheels (psutil/httpx мають wheels); `ENV MCP_HOST=0.0.0.0` (у контейнері інакше порт недоступний); non-root `app` лишається
- `Makefile` — прибрати `setup` (pyenv), `docker` (docker-compose), `dev` (`--reload` ігнорується), emoji/«Meest China»; лишити `install`, `start`, `test`, `lint`, `format`, `compile-deps`, `clean`
- `scripts/start.sh` — без pyenv/`.python-version`/`setup-pyenv.sh`/`MEEST_CAB_API`: перевірка наявності `.env`, `python server.py`. `scripts/launch_inspector.sh` — без змін
- `.gitignore` — прибрати рядок `ca/bundle.pem`
- `README.md` — переписати коротко (~50 рядків): що це, 6 тулів, запуск, env-змінні, що сервер без авторизації (лише локально, `127.0.0.1`) і працює від фіксованого `DEMO_USER_SUB`, `MCP_DATA_SOURCE` + схема JSON, тести. Без pyenv і company
- `tests/conftest.py` — замінити вміст: `os.environ.setdefault("MCP_RAG_TASK_NAME", "test-kb")` і `RAG_API_TOKEN` (фіктивне значення) на самому верху ДО імпорту `config`; прибрати `mock_cab_client`, `event_loop`, `mock_api_response`, `mock_context`
- `tests/test_abstract_tool.py` — стаби на `run_tool` з тими самими декораторами, що й у справжніх тулів; додати тест `load_description` (front-matter відрізається, нема файлу → помилка)
- `tests/test_utils.py` — лише `format_error_response` (без `traceback`)

**Тести нових мок-тулів (`tests/test_mock_tools.py`):** `mocks.balances.get`/`mocks.packages.list_for` для `DEMO_USER_SUB` і «чужого» sub → різні, не перетинні дані; тул завжди віддає дані `DEMO_USER_SUB` (чужих треків/балансу у відповіді немає); у схемах `get_user_balance`/`get_packages_list` немає `user_id`/`sub` (`model_fields`); sub без даних (monkeypatch константи в модулі тулу) → «недоступна»/«не знайдено»; фільтри `package_status_filter`/`country_name` дають очікувану підмножину (в т.ч. статус 23 з/без `sendingDate`); `get_order_information` знаходить 3 типи треків, невідомий → текст з «не знайдено»; `get_all_buyout_websites` групує за країнами; `MCP_DATA_SOURCE` (tmp-файл) підміняє дані; `search_in_knowledge_base` через `httpx.MockTransport`/monkeypatch: запит іде на `/knowledge_base/test-kb/search`, у тілі немає `rerank` і `None`-полів, є заголовок `Authorization: Bearer <RAG_API_TOKEN>`, повертається `result` як є; HTTP 404/5xx → рядок помилки від `catch_tool_errors`. **`tests/test_prompts.py`:** кожен із 6 тулів має `prompts/tools/<name>.md` з `version:`; множина зареєстрованих тулів у `server.py` == рівно ці 6; у `prompts/` немає назв видалених тулів.

## Зміни схеми БД
Не потрібні.

## Implementation steps
1. **Секрети/гігієна:** `.dockerignore`, прибрати `ca/bundle.pem` з `.gitignore`. `mcp/.env` НЕ читати і НЕ копіювати; він лишається поза комітами/образом. Розробник сам ротує токен `RAG_API_KEY` та GitLab PAT із `PIP_EXTRA_INDEX_URL` (вважати скомпрометованими) і створює новий `.env` з `.env.example`.
2. **Конфіг і залежності:** `config.py` (без JWT/issuer), `.env.example`, `requirements.in` → `requirements.txt`; `logger.py` (`LOG_TO_FILE`).
3. **Прибрати auth:** `server.py` без `JWTVerifier`/`auth_settings`, видалити `auth.py` і `tests/test_auth.py`; після кроку 6 `grep -rn "get_access_token\|from auth" --include=*.py .` має бути порожнім.
4. **Моки:** створити `mocks/*` (дані й шаблони копіювати з `resources/websites_buyout_info.py`, `get_package_status.py`, `get_product_order_list.py`, `get_buyout_request_status.py` ДО видалення).
5. **Описи:** створити `prompts/tools/*.md` (текст із class-атрибутів `description` + чистка), `load_description` в `abstract_tool.py`.
6. **Тули:** `rag_client.py`; змінити 5 тулів (`calculate_chargeable_weight` — лише прибрати `description`); `tools/__init__.py`; `server.py` (6 тулів, `load_description`, без auth, перейменування класу).
7. **Тести:** `test_abstract_tool.py`, `test_utils.py`, `test_mock_tools.py`, `test_prompts.py`, `pytest.ini`; видалити `test_tracking.py`. `python -m pytest tests -q` зелений.
8. **Чистка:** видалити файли/теки зі списку «Видалити»; `utils.py` → лише `format_error_response`.
9. **Інфраструктура:** `Dockerfile`, `Makefile`, `scripts/start.sh`, `README.md`.
10. **Перевірка:** розділ «Команди перевірки».

## Чекліст (критерій готовності з 02-mcp.md)
- [ ] Немає імпортів `meestcn_*`; немає `ca/`; немає `Jenkinsfile`/`.gitlab-ci.yml`/`cicd.yaml`/`docker-compose.yml`
- [ ] Немає company-хостів у коді/конфігу за замовчуванням (`MCP_ISSUER_URL` прибрано)
- [ ] У продукті немає зашитих реальних бізнес-даних — лише `mocks/*` і опційний `evals/fixtures/mcp_data.json` через `MCP_DATA_SOURCE`
- [ ] Кожен тул має Pydantic-схему й description із `prompts/tools/<name>.md` (з `version:` + `changelog`)
- [ ] MCP-сервер не вимагає авторизації (немає `auth.py`, `token_verifier`, `get_access_token`, JWT/issuer у конфігу)
- [ ] Лишається рівно 6 тулів: `calculate_chargeable_weight`, `get_all_buyout_websites`, `get_order_information`, `get_user_balance`, `get_packages_list`, `search_in_knowledge_base`
- [ ] `get_user_balance`/`get_packages_list` читають фіксований `DEMO_USER_SUB` і не приймають `user_id`/`sub` ззовні; фікстури інших sub не потрапляють у відповідь
- [ ] `/metrics`, `/info` без auth і без company-даних/секретів; dev-бінд `127.0.0.1`
- [ ] `.env` не потрапляє в образ/коміт; боєві токени позначені до ротації

## Команди перевірки
```bash
cd /home/monyaw/Desktop/courses_ai/practice_3/mcp
# 1) ніяких company-слідів (очікуємо порожній вивід, exit=1); .env навмисно виключено
grep -rIniE "meestcn|meest|cab\.meest|registry2\.mcn\.lan|mcn\.lan|gitlab\.mcn" . --exclude=.env --exclude-dir=__pycache__ --exclude-dir=.pytest_cache --exclude=mcp-rework.md; echo "exit=$?"
# 2) видалене справді відсутнє
ls ca Jenkinsfile .gitlab-ci.yml cicd.yaml docker-compose.yml validate_env.py resources configs 2>&1 | grep -vc "No such file"   # очікуємо 0
# 3) тести
python -m pytest tests -q
# 4) auth немає ні в коді, ні в конфігу (очікуємо порожній вивід)
grep -rIniE "jwt|get_access_token|token_verifier|MCP_ISSUER_URL|AuthSettings" . --include=*.py --include=*.example --include=*.in --exclude-dir=__pycache__
# 5) smoke (python server.py запущений) — без жодних заголовків
curl -s http://127.0.0.1:8003/info                                         # 200, 6 тулів, без company-даних
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8003/metrics     # 200
```
(`--exclude=mcp-rework.md` — бо цей план сам згадує ці слова.)

## Open questions
1. ~~Контракт rag~~ — вирішено: шлях `/knowledge_base/{name}/search`, `MCP_RAG_TASK_NAME` → `{name}`. Назва змінної лишається за спекою, хоча в rag це «knowledge base name».
2. **Де `prompts/tools/`**: у `mcp/prompts/tools/` (план) чи в корені репо поруч із `corpus/`, `evals/` (00-overall-plan)? Корінь ламає самодостатній Docker-контекст `mcp/`.
3. ~~rag і токен~~ — вирішено: `RAG_API_TOKEN` (статичний, `Bearer`), значення розробник додає сам у `.env`, не в `.env.example`.
4. **Демо-`sub`**: `DEMO_USER_SUB = "demo-user-1"` (константа в `mocks/__init__.py`) і ключі в `mocks/balances|packages` мають збігатися з `evals/fixtures/mcp_data.json`. Підтвердити назву/значення.
5. **03-assistant.md / 00-overall-plan** досі описують MCP-клієнта як «Bearer JWT» — синхронізувати (клієнт не шле заголовок; зайвий `Authorization` сервер ігнорує).
6. **Сценарій 403/401** (00-overall-plan, evals «403 без обхідного шляху»): MCP тепер не віддає ні 401, ні 403, role-gated тулів немає. Звідки брати 403 для evals (FAULTS на боці assistant чи окремий тул)?
7. **Domain-agnostic vs «той самий бот»**: 00-overall-plan забороняє логістичний домен, 02-mcp §2 залишає посилки/викупи/`MGRMY…` у схемах і описах. Реалізуємо за 02-mcp (як сказано); підтвердити, що це свідомо.
8. **`docs/MCP_ChatBot_Overview.md`**: видаляємо (план) чи переписуємо коротко під нову архітектуру?

## Risks
- Секрети: `mcp/.env` містить боєві `RAG_API_KEY` і PAT у `PIP_EXTRA_INDEX_URL` — ротація обов'язкова; без `.dockerignore` вони потрапляють в образ.
- Токен до rag: значення `RAG_API_TOKEN` розробник додає в `.env` сам (не в `.env.example`/код/логи); неправильне значення → 401 від rag, тул поверне рядок помилки. Токен не логувати.
- Сервер без авторизації: у Docker `MCP_HOST=0.0.0.0` — не публікувати порт назовні; у dev бінд `127.0.0.1`. Усі клієнти бачать дані одного `demo-user-1`.
- `rag` відповідає повільно (реранк) — `RAG_TIMEOUT=60` може бути замалим; `search_in_knowledge_base` поверне рядок помилки (через `catch_tool_errors`), а не виняток.
- Втрата шаблонів відповіді, якщо видалити `get_package_status`/`get_product_order_list`/`get_buyout_request_status` до копіювання форматів у `get_order_information` — порядок кроків 4–8 критичний.
- `get_order_information` не перевіряє власника трека (спека цього не вимагає для замовлень) — будь-який автентифікований `sub` бачить будь-який фікстурний трек.
- `/metrics` викликає `psutil.cpu_percent(interval=1)` усередині async-хендлера — блокує event loop на 1 с (існуюча поведінка, поза скоупом).
- Перегенерація `requirements.txt` може зсунути версії транзитивних залежностей — прогнати тести після неї.

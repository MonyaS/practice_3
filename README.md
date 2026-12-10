# Agent + MCP + RAG

Агент, який сам вирішує, коли шукати в корпусі, коли викликати інструменти і коли відповідати
користувачу напряму. Третій зріз курсового проєкту (`task.md`); повний план переробки — у
`tasks/00-overall-plan.md` і `tasks/01-rag.md`/`02-mcp.md`/`03-assistant.md`.

```
питання → assistant (agent loop: ліміти, trace, пам'ять, feedback, підтвердження дій)
            │  MCP-клієнт (streamable-http)
            ▼
         mcp: вузькі read-only інструменти + search_knowledge_base
            │  HTTP
            ▼
         rag: пошук по корпусу (dense retrieval, pgvector, реранкер)
```

Пошук по корпусу — це теж інструмент агента, доступний лише через `assistant → mcp → rag`;
прямого інструмента `rag` в агента немає. Домен — умисно нейтральний (логістика/викуп товарів
лише як приклад у `mcp/mocks` і `evals/fixtures`): фреймворк (цикл, trace, memory, side-effect
gate) не прив'язаний до конкретного бізнесу.

## Три сервіси

| | Що робить | Деталі |
|---|---|---|
| [`assistant/`](assistant/README.md) | Agent loop, MCP-клієнт, пам'ять, feedback, HTTP API | ліміти, FAULTS, confirm-flow, trace |
| [`mcp/`](mcp/README.md) | MCP-сервер: 6 read-only інструментів + `search_in_knowledge_base` | без авторизації (задокументовано, свідомо) |
| [`rag/`](rag/README.md) | Векторний пошук цілих документів (pgvector + реранкер) | FastAPI, Postgres |

## Запуск

```bash
cp .env.example .env     # заповнити OPENAI_API_KEY
make up                  # docker compose: postgres, rag, mysql, redis, assistant, mcp
make ingest               # індексація evals/fixtures/corpus у knowledge_base "policies"
make run                  # той самий up + CLI-чат (python main.py)
```

`make run` / `python main.py` піднімають увесь стек (`docker compose up -d --build`) і відкривають
термінальний чат проти щойно створеного асистента з усіма 6 MCP-інструментами. `/good`, `/bad
<текст>` оцінюють останню відповідь; підтвердження дій із побічним ефектом — `y/n`.

Юніт-тести кожного сервісу (без живої інфраструктури): `make test`. Живий інтеграційний прогін
(`evals/`, потребує реальний LLM-ключ і піднятий `mcp`+`rag`): `make evals` — див.
[`evals/README.md`](evals/README.md) і `REPORT.md`.

## Чому MCP, а не звичайний function calling

Інструменти з `mcp/` викликаються як function calling з точки зору LLM (`model.bind_tools`), але
самі вони живуть у окремому процесі, а не в коді `assistant/`:

- **Інший власник, інший life-cycle.** `mcp/` — окремий деплой з власними залежностями
  (`mcp>=2.1` конфліктує з `mcp<2`, яку вимагає `langchain-mcp-adapters` у `assistant/`): винести
  їх у різні процеси — єдиний спосіб використовувати обидві версії одночасно.
- **Багаторазовість.** Той самий сервер може віддавати ці інструменти будь-якому іншому
  MCP-клієнту (іншому агенту, іншій команді), а не лише цьому `assistant/`.
- **Межа довіри.** Валідація вхідних даних, allow-list операцій і відмова з поясненням (403 без
  спроби обійти) живуть на сервері інструментів, а не всередині промпту моделі — агент не може
  "уговорити" сервер дати більше прав, бо гейт у коді сервера, не в системному промпті.
- **Незалежний деплой і масштабування.** `mcp/` можна оновлювати, перезапускати і масштабувати
  окремо від `assistant/` — зміна тулу не вимагає передеплою агента.

## Пам'ять і feedback

Короткий підсумок (повний опис з прикладами до/після — `assistant/README.md` §Memory/Feedback):
факти користувача (`user_facts`, TTL 30 днів, найсвіжіші йдуть у системний промпт) і стиснення
історії треда після порогу токенів зберігаються per `user_id`. `POST
/messages/{id}/feedback {"rating":"bad","correction":"..."}` перетворює виправлення на факт —
наступна відповідь того самого користувача вже його враховує.

## Admin-панель

`http://127.0.0.1:3009/admin` — вбудована в `assistant` (не окремий сервіс): асистенти, треди/раны,
повідомлення, side-effect log, запам'ятовані факти, feedback прямо з MySQL. Логін — HTTP Basic,
пароль = той самий `AUTHORIZATION_TOKEN` (API використовує Bearer-заголовок, у браузері це не
підходить, тому для сторінок окремий Basic-гейт на той самий токен).

Create/edit/delete є для assistants, threads, messages (в середині треда), facts і промптів —
усе через ті самі класи/`sql_service`, що й REST API, без дублювання бізнес-логіки.

**Test chat** (`/admin/chat`) — живий чат із обраним асистентом через той самий пайплайн, що й
REST API (`Run.add_run` → `LLMAgent.invoke`/`resume`): новий тред позначається
`metadata.admin_chat`, повідомлення рендеряться як бульбашки через `display_body`, а якщо асистент
викликає side-effect інструмент, ран зупиняється (`requires_action`) і сторінка показує
Confirm/Decline — той самий гейт підтвердження, що в CLI/REST, тільки з браузера.

**Промпти** — два рівні, кожен на своєму місці в адмінці:
- **Per-assistant prompt** (мова + текст) — своя сторінка `/admin/assistants/<id>/prompts`
  (лінк з рядка асистента на `/admin/assistants`, щоб великий textarea не тулився в клітинку
  таблиці); CRUD через ті самі `Prompt`/`apps.prompts.sql_service`, що й `/assistants/<id>/prompts`
  REST API, разом із захистом "не видаляй останній промпт асистента".
- **Prompt variables** (`/admin/prompt-variables`) — глобальні дефолти для `{placeholder}` у
  текстах промптів; CRUD (upsert за іменем).

Код-рівневого системного промпту (`prompts/system/v1.md`) більше немає: `build_system_message()`
складає системне повідомлення лише з per-assistant промпту + фактів користувача +
`additional_instructions` — без окремого шару "правил для всіх асистентів", який жив поза
адмінкою в git-версіонованому файлі.

Свідомо **без** create/edit для:
- **runs** — рана створює реальний виклик LLM; "порожній" ран з адмінки не має сенсу. Можна тільки
  примусово виставити статус (наприклад, скасувати зависший run) або видалити.
- **side-effect log** — це саме той журнал ідемпотентності, який захищає від дублю дій (CRM-задача
  курсу). Рукописний рядок тут means "ця дія ніби виконалась", хоча насправді ні — тільки delete
  (знімає захист для конкретного ключа, якщо треба повторити тест).
- **feedback** — історичний запис оцінки реальної відповіді; редагування фальсифікує історію —
  тільки delete (модерація).

## Вартість

Оцінка на основі `evals/results/summary.json` (`gpt-4o-mini`, середні токени/крок із реальних
прогонів) — таблиця й розрахунок на 1000 запитів у `REPORT.md`.

## Репозиторій

```
rag/ mcp/ assistant/ corpus/(evals/fixtures) evals/ prompts/(assistant/prompts)
main.py Makefile docker-compose.yml README.md REPORT.md REFLECTION.md CLAUDE.md
.env.example .gitignore
```

Кожен сервіс має свій `.venv`/lock-файл і запускається окремим процесом (docker-compose сервіс
або, для `evals/`, короткоживучий підпроцес) — єдиного кореневого `pyproject.toml` немає: `mcp`
вимагає `mcp~=2.1`, а `assistant` (через `langchain-mcp-adapters`) — `mcp<2`, об'єднати їх в один
venv неможливо (рішення зафіксоване в `assistant/docs/tasks/feat_assistant-rework.md`).

У репозиторії немає `.env`, приватних пакетів, боєвих токенів і company-хостів.

# CLAUDE.md

Курсовий проєкт (не itstep-продукт). **Глобальні правила `~/.claude/rules/python.md` (itstep-стек,
`itstep-flask-core`, `itstep-*` пакети) тут НЕ діють** — рішення зафіксоване в
`assistant/docs/tasks/feat_assistant-rework.md` (Open question 2): жодних `itstep-*` залежностей,
звичайний Flask/FastAPI, `os.getenv`/`python-dotenv` замість `getenv.Env`, `logging.getLogger`
замість `itstep_logger`.

## Структура і де шукати рішення

`tasks/00-overall-plan.md` — цільова архітектура і фази. `tasks/01-rag.md` / `02-mcp.md` /
`03-assistant.md` — плани по сервісах. `assistant/docs/tasks/feat_assistant-rework.md` і
`mcp/docs/tasks/mcp-rework.md` — вже прийняті рішення по конкретних неоднозначностях плану
("Open questions" у кінці кожного файлу) — перевір їх ПЕРЕД тим, як повторно вирішувати те саме.

Три сервіси, три окремі `.venv`/lock-файли (`assistant/pdm.lock`, `mcp/requirements.txt`,
`rag/uv.lock`) — не об'єднувати в один `pyproject.toml`: `mcp` вимагає `mcp~=2.1`, а
`langchain-mcp-adapters` в `assistant` — `mcp<2`.

## Конвенції (усі три сервіси)

- Без leading-underscore імен функцій/методів (`_foo`) — лишаються тільки вже існуючі винятки,
  явно підтверджені в `feat_assistant-rework.md` Open q. 11.
- `from __future__ import annotations` + повна типізація, без `Any`.
- Файли context manager: `with open(...) as f:`, ніколи `open(file).read()` без `with`.
- Секрети лише з env, без дефолтів у коді для реальних ключів/паролів.

## Запуск і тести

`README.md` §Запуск (docker-compose, `main.py`/`make run`). Юніт-тести кожного сервісу — без живої
інфраструктури, фейкова/заскриптована модель (`assistant/src/tests/helpers.py::scripted`), SQLite
in-memory:

```bash
cd mcp && . .venv/bin/activate && python -m pytest tests -q
cd assistant && pdm run pytest src/tests -q
cd rag && uv run pytest -q test/
```

`assistant/test/` — старі live-тести проти запущеного сервера з реальним LLM-ключем; не входять у
дефолтний прогін. `evals/` — живий інтеграційний прогін усього стеку, бачить `evals/README.md`.

## Side-effect інструменти

`mcp/` зараз має лише read-only інструменти (задокументовано як відома межа в
`assistant/README.md`). Єдиний side-effect інструмент — локальний
`assistant/src/apps/ai_agent/tools/demo_side_effect.py::cancel_demo_order`, демо-фікстура для
гейту підтвердження/ідемпотентності. Додаючи новий side-effect інструмент: `metadata={"side_effect":
True}` на `StructuredTool`, і він автоматично підпадає під confirm-flow в `tool_layer.py`.

## Коміти

Коміти і push — тільки за явною командою користувача (навіть якщо попередній крок плану це
передбачає) — див. `tasks/00-overall-plan.md` §Repo wiring.

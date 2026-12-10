# feat: HW4 Крок 2 — вартість і затримка (benchmark, вартість 1000 запитів, оптимізація −30%)

Джерело вимог: PDF "Домашнє завдання 4", Крок 2. У `feat_hw4-hardened.md` він був виключений зі скоупу помилково;
користувач підтвердив, що робимо зараз. Правила проєкту: `CLAUDE.md` (без `itstep-*`, без `_name`,
`from __future__ import annotations`, типізація без `Any`, `with open`, секрети лише з env).
Коміти — лише за явною командою користувача.

## Goal
Закрити три вимоги Кроку 2: (1) TTFT / e2e / p50 / p99 на >=20 різних запитах, кілька прогонів, холодний
перший запит окремо, latency по етапах за trace; (2) вартість 1000 запитів з реального usage з датою перевірки цін;
(3) план оптимізації −30% + одна реалізована зміна + таблиця "до/після" в `REPORT.md`. Нових фіч у сервісах
не пишемо: усе вже трасується, треба агрегувати і виміряти.

## Approach
- **Один малий скрипт `evals/benchmark.py`, який перевикористовує `evals/run_tasks.py`** (імпорт `start_assistant`,
  `stop_assistant`, `create_assistant`, `read_trace`, `HEADERS`), а не розширення `run_tasks.py`: runner перевіряє
  *правильність* (pass/fail по checks, `fault`-групи), а бенчмарк міряє *час/гроші* на чистих запитах. Змішати їх —
  значить забруднити latency fault-задачами (таймаути 30–180 с, `llm_down`, `max_steps=1`) і зламати `run_tasks.py`.
  Лінь тут = мінімум нового коду, а не нуль скрипта: даних для p50/p99, TTFT, cold-запиту і cache hit/miss у готових
  `evals/results/*.json` просто немає (дивись "Що вже є / чого немає").
- **Два режими скрипта: `run` (жива вимірювальна частина) і `report` (чиста офлайн-агрегація trace-файлів
  + JSON результатів).** `report` працює і на старій теці trace (baseline "до" без ключів), і на новому прогоні —
  одна й та сама агрегація, нуль дублювання.
- **Етапи — з trace, не новою інструментацією.** `model_call.latency_ms` — точний час моделі. Час інструмента =
  `ts(tool_call) - ts(попередня model_call)` (model_call пишеться одразу після відповіді моделі, tool_call — після
  інструмента; для кількох tool-calls в одному кроці рахується накопичувально, тому береться лише для першого
  в кроці / сумарно на крок). Пошук+rerank сидять всередині `search_in_knowledge_base` -> окремо їх у assistant-trace
  не видно (див. нижче, мінімальна зміна в rag).
- **Оптимізація = кеш (вже в коді).** Не пишемо фічу, а міряємо її ефект і чесно показуємо залежність від hit-rate.
  Це єдиний крок, який точно не змінює поведінку агента на uncached-шляху, тому evals-гейт простий (див. п.4).

## Що вже є / чого немає (перевірено по файлах)

Є (локально, `evals/results/traces-94ca7b43/`, 62 файли, 60 `run_end`; відповідає `summary.json` 21:37; решта `traces-*`
— часткові перезапуски; **теки `traces-*` у `.gitignore`**, тобто лише на цій машині, а не в репо):
- `model_call`: `step, model, input_tokens, output_tokens, cached_tokens, cost_usd, latency_ms, tool_calls`;
  `run_end`: `steps, stop_reason, *_tokens, cost_usd`; `run_start`/усі події мають `ts`.
- `evals/results/<task>_run<N>.json`: `duration_s` (стінний годинник усього executor-а: кілька HTTP-викликів, створення
  асистента/треда — **не** e2e запиту).
- Попередній зріз (прикидка, підтвердити скриптом): e2e агент-прогону p50 ≈ 4.8 с, max 18.3 с; model_call p50 ≈ 1.3 с,
  max 6.8 с; `search_in_knowledge_base` за ts-gap ≈ 6.3–7.7 с — тобто **retrieval (rerank на CPU) домінує над моделлю**.
  Середній usage на агент-прогін: 1995 in (з них 1227 cached) / 133 out.

Чого немає (тому потрібен новий прогін, а не лише агрегація):
1. **TTFT** ніде не міряється. Agent loop НЕ стрімить: `streaming.py` спершу виконує весь run, потім ріже готову
   відповідь на слова. Тому TTFT по SSE (`перший delta`) ≈ e2e. Це чесна межа, її треба прямо написати в REPORT
   (справжній TTFT моделі потребував би потокового виклику LLM у `agent_loop` — поза скоупом, див. Open question 1).
2. **Холодний запит**: у старих trace немає ознаки; перший run кожного процесу assistant неідентифікований надійно.
3. **Розбивка пошук/rerank**: rag лише логує `Rerank: N candidates in X ms` (stdout контейнера); час
   `similarity_search` (embedding запиту + vector query) не логується взагалі.
4. **Cache hit/miss**: evals ходять через `/threads` + `/threads/{id}/runs` — цей шлях **не кешується**
   (кеш лише `POST /threads/runs` з inline `thread`, і лише для `CACHEABLE_TOOLS` або без інструментів).
   Hit також не створює run -> немає run-trace; лише `cache_check` у `<TRACE_DIR>/requests/*.jsonl`.
5. Старий прогін — Flask (pre-HW4), з каскадом таймаутів і fault-задачами в вибірці -> не репрезентативний як "до"
   для p99; придатний лише як довідковий baseline.

## Repositories affected

### `evals/` (+ корінь репо)
**Create:**
- `evals/benchmark_queries.yaml` — >=20 РІЗНИХ чистих запитів (без `faults`, без confirm): ~12 перенесених дослівно
  з non-fault задач `tasks.yaml` (no_tool, one_tool, multi_tool, retry_weak, not_in_corpus, missing_param, injection,
  version_conflict) + ~8–10 нових KB-запитів по корпусу `evals/fixtures/corpus` (щоб навантажити search+rerank). Поля:
  `id, input, tools, category`. Щонайменше 6 запитів лише з `CACHEABLE_TOOLS` + 3 без інструментів (інакше кеш нічого не
  покаже), решта — з `get_order_information`/`get_user_balance` (некешовані, тримають вибірку чесною).
- `evals/benchmark.py` — див. "Специфікація скрипта".

**Modify:**
- `REPORT.md` — ДОДАТИ новий `## 5. HW4 Крок 2: вартість і затримка` у кінець (розд. 1–4 не чіпати; в розд. 1 лише
  посилання-примітка не потрібна, бо старі числа лишаються як історичні).
- `evals/README.md` — 6–8 рядків "Benchmark": prerequisites (`docker compose up -d redis`), команди, оцінка вартості прогону.
- `docs/tasks/feat_hw4-hardened.md` — у рядку 3 замінити "крок 2 — benchmark — поза скоупом" на посилання на цей файл.

### `rag/`
**Modify:**
- `rag/src/apps/search/search_service.py` — у `search()` обгорнути `store.similarity_search(...)` таймером і залогувати
  рядок у форматі, ідентичному вже наявному `Rerank: ...` (наприклад `Vector search: k candidates in X ms`).
  Це єдина зміна коду сервісів; без неї "пошук" окремо від "rerank" не відокремити (потрібна вимогою). Поведінка не міняється.

## Специфікація `evals/benchmark.py` (без коду)

**`run`** — `python evals/benchmark.py run [--runs 3] [--warm-hits 3]`:
1. Піднімає assistant через `run_tasks.start_assistant("", 8, trace_dir)`; перед цим `os.environ["STREAM_CHUNK_DELAY_S"]="0"`
   (інакше `asyncio.sleep` 0.02 с × ~100 слів штучно роздуває e2e по SSE на ~2 с) і `TRACE_DIR=<results>/bench-<ts>/`.
   Потрібен живий Redis (`REDIS_URL`) — для rate limit/budget/cache.
2. Для кожного запиту окремий assistant (`create_assistant`), потім:
   - **Uncached-шлях (TTFT/e2e/етапи):** `--runs` разів `POST /threads/runs/stream`, вимірюється `time.perf_counter` на
     клієнті: `ttft_s` = до першого `event: delta`, `e2e_s` = до `event: run_completed`, `run_id` береться з `run_started`
     (для стику з `<trace_dir>/<run_id>.jsonl`). Стрім не кешується -> завжди повний прогін.
   - **Cache-шлях:** `POST /threads/runs` (inline thread): 1-й виклик = miss (повний run, наповнює кеш), далі `--warm-hits`
     викликів = hit. Пишемо `e2e_s`, `cached` (поле відповіді), `X-Trace-Id`; для miss — `run_id` з тіла.
3. **Холодний запит:** найперший виклик усієї сесії позначається `cold=true` і виключається з warm-агрегатів
   (звітується окремим рядком). Щоб він був холодним і для rag (ледача завантаження bge-reranker), перед `run` користувач
   робить `docker compose restart rag-api mcp` — це крок у README; інакше `cold` означає лише холодний процес assistant.
4. Пише `evals/results/benchmark-<ts>.json` — плоский список записів (`query_id, mode, cold, ttft_s, e2e_s, cached,
   run_id, trace_id`) + блок `meta` (модель, дата, git sha, `RERANKER_CANDIDATES`, ціни, чи був restart rag).
5. Збирає rag-логи за вікно прогону (`docker compose logs --since <ts> rag`) у файл `bench-<ts>/rag.log` для розбивки пошуку.

**`report`** — `python evals/benchmark.py report --traces DIR [--records FILE] [--rag-log FILE]` (чиста функція над файлами,
без мережі; покривається одним `assert`-self-check на синтетичному trace — єдина нетривіальна логіка це перцентилі і gap):
- **Перцентилі:** `statistics.quantiles` / nearest-rank для p50, p99 (для N≈60 p99 — по суті max; у REPORT явно написати
  кількість спостережень і що p99 при цьому N оцінка грубa; p90 додати поруч).
- **Етапи за trace (поля/формат):**
  | Етап | Джерело | Як рахується |
  |---|---|---|
  | model | `model_call.latency_ms` | прямо, per call; сума per run |
  | tools (не-пошук) | ts-gap | `tool_call.ts − попередній model_call.ts` |
  | пошук (embedding+vector) | rag-лог `Vector search: ... X ms` | агрегат p50/p99 по логу |
  | rerank | rag-лог `Rerank: N candidates in X ms` | агрегат p50/p99 по логу |
  | MCP/HTTP-накладні | залишок | `search tool_call gap − (vector + rerank)` по p50 |
  | e2e | клієнт `e2e_s` (live) або `run_end.ts − run_start.ts` (офлайн) | |
  Агрегація етапів — незалежні перцентилі на етап (не join по запиту): достатньо для таблиці, і не потребує
  кореляції рядків логу rag з викликами.
- **Вартість:** для live — сума `run_end.cost_usd` (тепер реальна: `DEFAULT_MODEL_PRICES` містить `gpt-4o-mini`; старий
  `cost_usd=0.0` був лише через відсутній `MODEL_PRICES`). Для старої теки (cost=0) — перерахунок тією ж формулою, що
  `debug_middleware.calculate_cost` (з урахуванням `cached_tokens` за ціною `cache`), з прямим імпортом константи цін.
  Вартість 1000 = `mean(cost per request) × 1000`, де "request" = HTTP-запит до чату, а не агент-прогін (idempotency/feedback
  роблять по 2 run на задачу — у benchmark_queries таких немає, тож 1 запит = 1 run).
- **Вартість поза LLM — явно в REPORT:** embedding запиту (`BAAI/bge-m3`) і rerank (`BAAI/bge-reranker-v2-m3`) — **локальні
  моделі на CPU**, платних API-токенів немає -> $0 за токенами, але є витрати часу CPU (бачимо в latency, не в USD).
  Суддя (LLM-as-judge) в eval-пайплайні відсутній: перевірки — рядкові `checks` у `run_tasks.py` -> $0. Ці рядки таблиці
  заповнити нулями з поясненням, а не пропустити.
- **Ціни з датою:** взяти з `config.DEFAULT_MODEL_PRICES` (gpt-4o-mini $0.15 in / $0.60 out / $0.075 cached per 1M),
  у REPORT вказати **дату перевірки і URL офіційної сторінки цін**. Я не можу це перевірити з цієї сесії (немає мережі) —
  користувач/виконавець звіряє ціни з офіційною сторінкою в день прогону і ставить дату (див. Open question 2).
  `gemini-3.6-flash` у таблиці — лише fallback і в бенчмарку не використовується; якщо ціна невірна — позначити.

## Зміни схеми БД
Не потрібні.

## План оптимізації −30% (для REPORT)
Мета: −30% вартості (LLM-токени — єдина платна стаття) і, окремо, затримки.
1. **[РЕАЛІЗОВАНО, лише вимірюємо] Response cache** (`runs/cache.py`): hit = $0 і ≈ мілісекунди (без моделі, без rag, без треда/ліміту/бюджету).
   Економія = `hit_rate × cost_miss`. Прийнятий результат: порівняння "до" (кеш-miss, повний run) / "після" (hit) по тих самих
   запитах + зважений сценарій: cost/1000 при hit-rate 30/50/70%. **Чесно позначити:** hit-rate у бенчмарку синтетичний
   (повтори запитів, зі зведеного `--warm-hits`), реальний трафік його не гарантує; −30% досягається, лише якщо частка
   cacheable-запитів, що повторюються, >= ~30% (для кешованої підмножини). Лише кешовані категорії (`CACHEABLE_TOOLS` + без
   інструментів) — запити з `get_user_balance`/`get_order_information`/side-effect кеш не зачіпає, і це розбирається в таблиці
   окремим рядком, а не ховається в середньому.
2. **[ЗАПАСНИЙ, не реалізується, якщо п.1 дає ціль]** `RERANKER_CANDIDATES` 20 -> 10 (env, без коду): зменшує rerank-час (домінує в
   search ≈ 6–7 с) ≈ вдвічі. Але міняє якість retrieval -> потребує повного прогону evals; не робити без потреби.
3. **[НЕ ПОТРІБНО]** prompt caching: OpenAI вже кешує префікс автоматично (1227 з 1995 вхідних токенів cached) — враховано в цінах.

**Гейт прийняття (вимога PDF "evals з тими самими порогами лишились зеленими"):** у репо явних числових порогів немає (grep
по `tasks/00-overall-plan.md` — порожньо), тому "ті самі пороги" = **baseline `evals/results/summary.json` (overall 0.667 і
pass rate по кожній категорії не нижче)**. Кеш не чіпає `/threads/{id}/runs` (шлях evals), тож гейт = (а) повний
`python evals/run_tasks.py` після змін дає по-категорійно не гірше за baseline; (б) `cd assistant && pdm run pytest src/tests -q`
зелений (там уже є `test_cache*`). Baseline сам по собі "не зелений" у розумінні 100% — його провали задокументовані
в REPORT розд. 2 (флакі перевірки, а не регресії); новий прогін має їх не погіршити, а не виправити.

## Таблиця "до/після" в REPORT розд. 5 (формат)
| Метрика | До (miss / повний run) | Після (cache hit) | Δ | Джерело |
Рядки: TTFT p50/p99, e2e p50/p99, середня вартість запиту, вартість 1000 запитів (при hit-rate 0/30/50/70%), токени/запит.
Окремі підтаблиці: (а) cold vs warm; (б) розкладка latency по етапах (model / tools / search / rerank / MCP-overhead);
(в) вартість 1000: input/output/cached/embedding($0)/rerank($0)/judge($0); (г) ціни + дата перевірки.
Розділ 5 додається в кінець; існуючі розд. 1–4 не переписуються.

## Implementation steps
1. **(офлайн, зараз, без ключів)** Написати `evals/benchmark.py report` + self-check; прогнати на `evals/results/traces-94ca7b43/`
   -> попередній baseline: p50/p99 e2e, model vs tool gap, токени, вартість з `cached_tokens`. Позначити в REPORT як
   "pre-HW4 (Flask) довідково, не заміна живому прогону".
2. `rag/src/apps/search/search_service.py`: лог часу `similarity_search`. Юніт-тести rag (`cd rag && uv run pytest -q test/`) зелені.
3. Написати `evals/benchmark_queries.yaml` (>=20 різних запитів, розподіл категорій вище).
4. Написати `evals/benchmark.py run` (stream/TTFT, cache miss/hit, cold-мітка, збір rag-лога, запис JSON). Перевірити сухо,
   без LLM: прогнати проти `scripted`-моделі нереально (skript — лише в юніт-тестах), тому на цьому кроці — лише
   `report` на синтетичних записах і `python -m py_compile`.
5. **[РУЧНИЙ ПРОГІН користувача, реальні гроші]** `docker compose up -d redis`; `docker compose restart rag-api mcp`;
   `cd evals && ../assistant/.venv/bin/python benchmark.py run --runs 3 --warm-hits 3`. Орієнтовна ціна: ~20 запитів × (3 stream + 1 miss) ≈ 80
   run-ів × ≈$0.0003 ≈ **<$0.05** на gpt-4o-mini; Gemini fallback не задіюється.
6. `python evals/benchmark.py report --traces <bench-dir> --records <benchmark-*.json> --rag-log <bench-dir>/rag.log` -> цифри для REPORT.
7. **[РУЧНИЙ ПРОГІН]** `python evals/run_tasks.py` -> звірити `summary.json` з baseline (гейт). Зберегти baseline-копію
   `summary.json` **до** прогону (файл перезаписується).
8. Додати розд. 5 у `REPORT.md` (таблиці вище) і 3–5 рядків у `evals/README.md`; виправити рядок 3 у `feat_hw4-hardened.md`.

## Що можна зробити тут офлайн vs що потребує користувача
| Дія | Офлайн (ця сесія) | Потребує живого стеку/ключів |
|---|---|---|
| Код `benchmark.py report`, self-check, `py_compile` | так | — |
| Baseline-розкладка latency/вартість зі старої теки trace | так | — |
| Лог-рядок у rag, `benchmark_queries.yaml`, README/REPORT-каркас | так | — |
| Юніт-тести assistant/rag | так (fakeredis/SQLite) | — |
| TTFT, cold, p50/p99 нового коду (FastAPI) | **ні** | так (`OPENAI_API_KEY`, redis, rag+mcp, restart rag) |
| Cache hit/miss до/після з реальним usage | **ні** | так |
| Підтвердження евал-гейту проти baseline | **ні** | так (повний `run_tasks.py`) |
| Дата/джерело цін | **ні** (немає мережі) | людина звіряє з офіційною сторінкою |

Цифри в розд. 5 REPORT, яких немає в живому прогоні, мають бути чітко позначені "офлайн/старий прогін" — не видавати
за вимір нового коду.

## Open questions — resolved
1. **TTFT:** прийнято як чесна межа — документується в REPORT, `agent_loop.py` не змінюється.
2. **Ціни:** перевірено напряму на `developers.openai.com/api/docs/pricing` (2026-12-10): `gpt-4o-mini` —
   $0.15 / $0.60 / $0.075 за 1M (input/output/cached) — співпадає з `config.DEFAULT_MODEL_PRICES`, нічого правити.
   У REPORT розд. 5 вказати цю дату й URL як джерело перевірки. `gemini-3.6-flash` не задіяний у benchmark —
   не перевіряється.
3. **Eval-пороги:** прийнято — "ті самі пороги" = baseline `evals/results/summary.json` (overall + по категоріях), без регресій.
4. **hit-rate сценарій:** прийнято синтетичний повтор запитів (з чесним застереженням у REPORT, п.1 "План оптимізації").

## Risks
- **Кеш = −30% лише за умови повторів.** Без реального hit-rate цифра синтетична; не презентувати як гарантовану економію.
- **p99 на ~60 спостережень** статистично слабкий (≈ max); збільшити `--runs` лише якщо користувач готовий платити (дешево).
- **Тека `traces-*` у `.gitignore`** — baseline відтворюється лише локально; у REPORT зберегти самі агреговані числа + дату.
- **Cold "лише для assistant"**, якщо rag не рестартували (reranker вже в пам'яті) — перевірити/зазначити в `meta.rag_restarted`.
- **`STREAM_CHUNK_DELAY_S` не обнулити** -> e2e/TTFT по стриму завищені на секунди; скрипт має виставити 0 сам.
- **Rate limit 60/хв на асистента:** окремий assistant на запит + послідовні виклики, але перевірити, що `--warm-hits` не впирається в ліміт.
- **Парсинг rag-логів** залежить від формату `LOG_FORMAT`; звірити з реальним виводом при реалізації.

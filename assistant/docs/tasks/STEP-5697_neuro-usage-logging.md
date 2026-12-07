# STEP-5697: [FS] Логирование прямых Gemini-вызовов в neuro (для ai-dashboard)

## Goal
ai-dashboard.itstep.org берёт данные о затратах на ИИ из neuro. В `assistant` путь
Gemini идёт напрямую в Google (`ChatGoogleGenerativeAI` + `GEMINI_TOKEN`) в обход
шлюза neuro, поэтому его расходы нигде не учитываются. Нужно пост-фактум логировать
каждый прямой вызов Gemini в neuro через `itstep_neuro_client` →
`NeuroService().add_logs(LogRequest(...))`. Вызовы через `NeuroChatModel`
(OpenAI/Claude/DeepSeek/Grok) neuro логирует сам — их дублировать нельзя.

## Approach
Проект — **Pattern A** (domain-driven, `src/apps/{domain}`, SQLAlchemy). Gemini-ветка
остаётся прямой в Google (нативный tool-calling — осознанное решение, не меняем).

**Выбранная точка внедрения: отдельный `BaseCallbackHandler` (`NeuroUsageLogger`),
подключаемый в `callbacks=[...]` ТОЛЬКО в gemini-ветке `build_chat_model()`.**

Обоснование выбора среди альтернатив:
- **(а) отдельный колбэк только в gemini-ветке — ВЫБРАНО.** `build_chat_model()`
  (`ai_agent_class.py:430-448`) — единая точка ветвления; callback на модели получает
  `on_llm_end` с готовым `usage_metadata` на КАЖДЫЙ LLM-вызов (tool-loop, субагенты).
  Подключение только в gemini-ветке структурно исключает дублирование neuro-вызовов
  (там своя ветка `NeuroChatModel`, которую neuro логирует сам). Модель из
  `build_chat_model()` передаётся и в `custom_create_deep_agent(model=...)`
  (`ai_agent_class.py:553,577`), поэтому субагенты покрываются автоматически.
- **(б) внутрь `DebugHandler` — отклонено.** `DebugHandler` вешается в ОБЕ ветки
  (`:436` и `:443`), логирование внутри него отправляло бы в neuro и neuro-вызовы →
  дублирование. Плюс смешение ответственностей (debug-лог vs биллинг).
- **(в) после `_invoke_with_retry` — отклонено.** Один запрос пользователя = много
  LLM-вызовов (tool-loop + субагенты + суммаризация); на этом уровне доступен только
  финальный ответ, промежуточные вызовы и их токены потеряются.

**Гранулярность: одна запись `add_logs` на каждый LLM-вызов** (не агрегация за run).
В neuro цена считается на запись через `TokenPriceCalculator` по префиксу имени модели
(`tokens/1e6 × price`), запись зеркалится в `ai_cost_stats` при `cost > 0` и пустых
`credentials`. Дробление на вызовы даёт корректную сумму и совпадает с поведением
`NeuroChatModel` (тот тоже логирует по вызову). Цену НЕ считаем и НЕ передаём —
`GeminiPricing` из `debug_middleware.py` НЕ переиспользуем (хардкод под gemini-3.1-pro).
В `model` передаём РЕАЛЬНОЕ имя (`self.assistant.model`, напр. `gemini-3.1-pro-preview`),
чтобы префикс сматчился с ценником в neuro.

**Неблокирующее и непадающее логирование.** Основной флоу `runs` синхронный
(`runs/urls.py`: `return llm.invoke()`), а `add_logs` — синхронный `requests.post`
с `timeout=30`, без ретраев, кидает `ValueError` при ошибке. Поэтому отправку в neuro
из `on_llm_end` выполняем в **фоновом daemon-потоке** (`threading.Thread`) с
`try/except`, который только логирует ошибку через `itstep_logger` и не пробрасывает её.
Celery для этого НЕ используем: celery в проекте настроен под отдельные периодические
задачи (`logbook_analyze`), а токены/usage доступны прямо в момент `on_llm_end` в
процессе runs; протаскивать их в брокер — лишняя сложность и точка отказа. Фоновый
поток проще, изолирует таймаут 30с от ответа пользователю и не требует сериализации.

## Repositories affected

### `/home/vadim/projects/assistant/` (Python 3, Flask, itstep-стек, Pattern A)

**Dependencies (pyproject / pdm.lock):**
- `pyproject.toml` — добавить зависимость `itstep-neuro-client` (приватный индекс
  `https://pypi.itsrv.xyz/simple` уже настроен).
  **Версия: `1.0.4`** — изначально планировалась `1.0.1` (как в `ai_calls`), но при
  подготовке staging-ветки выяснилось, что в `origin/staging` пакет уже стоит версии
  `1.0.4`. Чтобы линии не разошлись и merge master→staging не конфликтовал, в обеих
  выставлена `1.0.4`. API сверен по тегам пакета: `LogRequest` (все поля),
  конструктор `NeuroService(api_host=, api_key=)` и эндпоинт `POST /api/v1/logs`
  в `1.0.1` и `1.0.4` идентичны, поэтому код правок не требует.
  **ВНИМАНИЕ:** в песочнице сеть к приватному PyPI может не работать — если `pdm add`
  падает по сети, правку `pyproject.toml` + `pdm.lock` выполняет разработчик локально.
  Это блокирующий шаг для запуска кода, но не для написания самого кода логгера.

**Create:**
- `src/apps/ai_agent/tools/neuro_usage_logger.py` — новый
  `class NeuroUsageLogger(BaseCallbackHandler)` рядом с `DebugHandler`
  (та же папка `tools/`, тот же паттерн колбэков). Содержит:
  - `__init__(self, service, model, project_id, config)` — принимает реальное имя
    модели (`self.assistant.model`), `service` (напр. `"gemini"` / `self.assistant.provider`),
    `project_id` из `config.projectId.get()`, и `config`-dict с контекстом отладки
    (`assistant_id`, `run_id`, `thread_id`).
  - `on_llm_end(self, response, **kwargs)` — достаёт `usage_metadata` из
    `response.generations[0][0].message` (как в `DebugHandler.on_llm_end`,
    `debug_middleware.py:74-80`): `input_tokens`, `output_tokens`,
    `input_token_details.cache_read`. Собирает текст промпта/ответа (обрезанные,
    см. Open questions), формирует `LogRequest(...)` и отправляет через фоновый поток.
  - приватный `_send(request)` — `try: NeuroService().add_logs(request) except Exception`
    → только `log.error(...)`, без rethrow. Запускается в
    `threading.Thread(target=self._send, args=(request,), daemon=True).start()`.
  - `status="success"` для нормального `on_llm_end`; предусмотреть
    `on_llm_error(self, error, **kwargs)` → отправить запись со `status="fail"`
    (проверить сигнатуру у langchain BaseCallbackHandler).

**Modify:**
- `src/apps/ai_agent/ai_agent_class.py:432-440` — в gemini-ветке `build_chat_model()`
  добавить в `callbacks=[DebugHandler(), NeuroUsageLogger(service=self.assistant.provider,
  model=model or self.assistant.model, project_id=projectId.get(), config={...})]`.
  Импорт `NeuroUsageLogger` вверху файла; импорт `projectId` из `config.config`
  (проверить, не импортирован ли уже — `GEMINI_TOKEN` оттуда уже тянется).
  В `NeuroChatModel`-ветку (`:441-448`) НИЧЕГО не добавлять.
- `rest/neuro/` — добавить `.http` снипет-заметку о том, что прямые Gemini-вызовы теперь
  логируются в neuro (или обновить README). Реального нового HTTP-эндпоинта в assistant
  не появляется (логирование исходящее), поэтому Swagger `@OA`/новые роуты не нужны.

**Проверено и исключено из скоупа (зафиксировать, не трогать):**
- `src/apps/ai_agent/deep_agent.py` — **мёртвый/экспериментальный файл.** Импортирует
  `from deepagents import create_deep_agent` и нигде не импортируется рабочим флоу
  (рабочий путь — `custom_deep_agent.custom_create_deep_agent`, `ai_agent_class.py:24`).
  Прямой `init_chat_model("google_genai:gemini-2.5-flash")` (:38-40) в проде не
  исполняется. НЕ трогаем.
- `src/apps/flows/flow_engine.py` — свои LLM-клиенты создаёт ТОЛЬКО через
  `NeuroChatModel` (`_make_model`, :70-71), прямых вызовов в Google нет → neuro логирует
  сам, дополнительное логирование не нужно.
- `src/apps/documents/milvus_services/milvus_service.py:3-17` —
  `HuggingFaceEmbeddings("BAAI/bge-m3")` работает локально, внешних платных вызовов нет →
  логировать не надо.
- `rest/neuro/checkOpenAi_direct.http` и прочие `rest/**/*.http` — ручные IDE-сниппеты,
  не код.

## Implementation steps
1. Добавить зависимость `itstep-neuro-client==1.0.4` (`pdm add ...`; при сетевой ошибке
   в песочнице — отдать шаг разработчику, зафиксировать в PR).
2. Создать `src/apps/ai_agent/tools/neuro_usage_logger.py` с `NeuroUsageLogger`
   (fire-and-forget в daemon-потоке, `try/except` + `log.error`, без rethrow;
   `LogRequest` с реальным именем модели, токенами, обрезанными prompt/response,
   `project_id`, отладочным `config`).
3. Подключить `NeuroUsageLogger` в gemini-ветке `build_chat_model()`
   (`ai_agent_class.py:432-440`), НЕ трогая neuro-ветку.
4. Обновить доки: `README.md` / `rest/neuro/*.http`-заметка о логировании прямых Gemini.
5. Тесты: добавить `src/tests/` (и/или `test/`) кейс на `NeuroUsageLogger` — мок
   `NeuroService.add_logs`, проверить: (а) для gemini формируется корректный `LogRequest`
   с реальным моделью и токенами; (б) исключение из `add_logs` не пробрасывается наружу;
   (в) для `NeuroChatModel`-ветки логгер не подключается (нет дублей).

## Open questions
- **Обрезка prompt/response.** Транскрипты бывают по 20k+ токенов, вложения — большие.
  `LogRequest.prompt`/`response` — обязательные строки. Предлагаю ограничивать длину
  (напр. первые N символов + маркер обрезки), не отправляя мегабайты. Уточнить у
  разработчика приемлемый лимит и нужен ли вообще полный текст для дашборда (возможно
  достаточно короткого превью — цена всё равно считается из токенов, а не из текста).
- Что писать в `service` для gemini: `self.assistant.provider` (== `"gemini"`) или
  фиксированную метку. Подтвердить, что neuro корректно матчит цену по `model`-префиксу
  независимо от `service`.
- Класть ли `assistant_id`/`run_id`/`thread_id` в `LogRequest.config` для отладки
  (рекомендую да — полезно для трассировки в дашборде/логах neuro).

## Risks
- **Сеть к приватному PyPI в песочнице** может не работать → шаг `pdm add` отдать
  разработчику; иначе код не запустится (импорт `itstep_neuro_client` упадёт).
- **Двойной учёт**, если логгер по ошибке попадёт в `NeuroChatModel`-ветку — строго
  держать его только в gemini-ветке (`:432-440`).
- **Фоновый поток и жизненный цикл процесса**: daemon-поток может не успеть отправить
  запись при завершении процесса. Для синхронного runs-флоу это редкий край; при
  необходимости — короткий `join(timeout)` не делать (вернёт блокировку). Приемлемо
  терять единичные записи ради неблокирующего ответа — согласовать.
- **Объём данных**: без обрезки prompt/response можно слать мегабайты в neuro и раздуть
  его БД — обязательно ограничить (см. Open questions).

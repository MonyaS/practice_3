# hotfix: останнє повідомлення користувача йшло в модель двічі

**Репо:** `microservices/assistant` · **Гілка:** `hotfix_assistant-duplicate-user-message` · **Jira:** немає (hotfix)

## Симптом

Дамп запиту до OpenAI для розбору відео заходу (асистент `ai_crm_video_analyze`, маршрут
CRM → neuro → ai `AnalyzePresentation` → neuro `localAssistant` → assistant): три повідомлення,
`system` і два `user` по 43 075 символів, ідентичні байт у байт (`identical: True`).
Транскрипт на ~19k токенів платився двічі.

## Причина

`LLMAgent.invoke` (гілка без subagents):

1. весь `thread.messages`, включно з останнім human, клався в `InMemoryChatMessageHistory`
   і рендерився через `MessagesPlaceholder("chat_history")`;
2. те саме останнє повідомлення бралось як `user_input = messages[-1].content` і рендерилось
   ще раз через `("user", "{input}")`, що стоїть одразу після історії.

Введено комітом `1678e6e` 2025-09-04 (salabai_m, "many updates; first start"): збірку історії
перенесли з `run.py` в клас асистента, і зріз `chat_history[:-1]`, який був у першій версії
`aa09916` від 2025-09-03, загубився. Пережило рефакторинги `7a76f44`, `ad1a6d7`, `4ded994`,
`531eca0`, `7847848`. На коротких чатах непомітно; проявилось на транскриптах (CRM-5510).

## Зміни

- `src/apps/ai_agent/prompt_builder.py` (новий, без залежностей від БД):
  `split_last_user_message(messages)` віддає історію без останнього human і саме це
  повідомлення; `build_assistant_prompt(system, additional)` будує шаблон, де `input` —
  `MessagesPlaceholder`, а не рядок `"{input}"`.
- `src/apps/ai_agent/ai_agent_class.py`: історія в memory без останнього повідомлення;
  `invoke_dict["input"] = [last_message]` (готовий `HumanMessage`, тому вкладення не губляться:
  блоки контенту для gemini, `additional_kwargs["attachments"]` для neuro).
- `src/tests/prompt_builder_tests.py`: відтворення бага на старому шаблоні (2 human) і
  доказ на новому (1 human), у т.ч. прогін через справжні `create_tool_calling_agent` +
  `AgentExecutor` + `RunnableWithMessageHistory` з фейковою моделлю.

Гілка з subagents (`initialize_llm_agent_from_assistant`) не зачеплена: там повідомлення
йдуть списком без `{input}`. Sequential-flow отримує текст як і раніше.

## Доказ

Старий шаблон, той самий вхід:
```
system | SYS
human | ТРАНСКРИПТ ...
human | ТРАНСКРИПТ ...
```
Новий, через реальну обв'язку агента (`RecordingModel._generate`):
```
[('system', 'SYS'), ('human', 'привіт'), ('ai', 'вітаю'), ('human', 'ТРАНСКРИПТ')] {'attachments': [1]}
```
```
pytest tests/prompt_builder_tests.py tests/attachments_tests.py -q
29 passed in 4.16s
```
`generation_flow_tests.py` потребують запущеного сервера, локально не ганялись.

## Ризики

- `RunnableWithMessageHistory` після відповіді дописує `input` у memory: memory одноразова
  на run, на збереження у БД не впливає.
- Порожній `input=[]` (тред закінчується не human) не створює порожнього user-повідомлення.

## Поза скоупом (окремо, репо `ai`)

Whisper ріже транскрипт на 2-секундні сегменти (тайм-коди ~30% токенів) і обрізає його на
33 хв при кадрах до 56 хв.

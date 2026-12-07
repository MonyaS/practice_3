# Поэтапный флоу (sequential_flow) — инструкция по использованию

## Что это
Диалог по этапам, где переходами между этапами управляет ИИ. Модель:
- **assistant** с `assistant_type = "sequential_flow"` — «контейнер» флоу (провайдер/модель берутся из него, через NeuroChatModel);
- **stage** (этап) — свой `prompt` и свой набор `tools`; ровно один этап помечается `is_initial = true` (точка входа);
- **transition** (переход) — из этапа A в этап B с условием на естественном языке (`condition`); ИИ-роутер на каждом сообщении решает, выполнено ли условие;
- **состояние треда** — текущий этап треда хранится в БД, обновляется автоматически.

Логика на каждом сообщении: роутер смотрит переходы текущего этапа (по возрастанию `priority`) → если условие выполнено, тред переходит на целевой этап → агент этапа (с его промптом/тулами) формирует ответ.

## Эндпоинты

Заголовки для всех запросов: `Authorization: Bearer <TOKEN>`, `Content-Type: application/json`.
Base URL: прод `https://assistant.itstep.org`, тест `https://assistant.itsrv.xyz`.

### Этапы (stages)
- `POST /assistants/{assistant_id}/stages` — создать этап. Тело: `{ "name": str, "prompt": str, "tools": [str], "is_initial": bool }`
- `GET /assistants/{assistant_id}/stages` — список этапов ассистента
- `GET /stages/{stage_id}` — получить этап
- `POST /stages/{stage_id}` — изменить этап (любые поля: name/prompt/tools/is_initial)
- `DELETE /stages/{stage_id}` — удалить этап

### Переходы (transitions)
- `POST /stages/{stage_id}/transitions` — создать переход ИЗ этого этапа. Тело: `{ "to_stage_id": str, "condition": str, "priority": int }`
- `GET /stages/{stage_id}/transitions` — список переходов этапа
- `POST /transitions/{transition_id}` — изменить переход
- `DELETE /transitions/{transition_id}` — удалить переход

`condition` — обычный текст, например `"пользователь предоставил номер телефона"`. `priority` — порядок проверки условий (меньше = раньше).

### Запуск флоу — 2 способа

**А. Прямой эндпоинт** (проще для отладки):
`POST /threads/{thread_id}/flow` — тело `{ "assistant_id": str, "content": str }`
Ответ: `{ "response": str, "stage_id": str, "stage_name": str, "transitioned_from": str|null }`

**Б. Штатный путь** (как обычный ассистент): для ассистента с `assistant_type=sequential_flow` обычный прогон сам роутится во флоу:
1. `POST /threads/{thread_id}/messages` — `{ "role": "user", "content": str }`
2. `POST /threads/{thread_id}/runs` — `{ "assistant_id": str }`
3. Ответ сохраняется как assistant-сообщение с `metadata.stage_id` и `metadata.transitioned_from`; run завершается со `status=completed`.

## Полный пример (флоу «телефон → адрес»)

```bash
BASE=https://assistant.itsrv.xyz
TOKEN=<ваш токен>
H=(-H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json")

# 1. Ассистент типа sequential_flow
curl -X POST $BASE/assistants "${H[@]}" -d '{
  "provider":"gemini","model":"gemini-2.5-flash",
  "assistant_type":"sequential_flow","name":"Flow demo",
  "prompts":[{"language":"uk","text":"Ти ввічливий помічник."}]
}'   # -> assistant_id (aid)

# 2. Этапы (первый — is_initial)
curl -X POST $BASE/assistants/$aid/stages "${H[@]}" -d '{
  "name":"Дізнатися телефон","prompt":"Ввічливо попроси у користувача номер телефону.","is_initial":true
}'   # -> stage_phone
curl -X POST $BASE/assistants/$aid/stages "${H[@]}" -d '{
  "name":"Дізнатися адресу","prompt":"Подякуй за телефон і попроси адресу доставки."
}'   # -> stage_addr

# 3. Переход phone -> addr по условию
curl -X POST $BASE/stages/$stage_phone/transitions "${H[@]}" -d '{
  "to_stage_id":"'"$stage_addr"'","condition":"користувач надав номер телефону","priority":0
}'

# 4. Тред
curl -X POST $BASE/threads "${H[@]}"   # -> thread_id (tid)

# 5. Прогон (способ А)
curl -X POST $BASE/threads/$tid/flow "${H[@]}" -d '{"assistant_id":"'"$aid"'","content":"Привіт!"}'
#   -> stage_name="Дізнатися телефон", transitioned_from=null (условие не выполнено — остаёмся)
curl -X POST $BASE/threads/$tid/flow "${H[@]}" -d '{"assistant_id":"'"$aid"'","content":"Мій номер 0501234567"}'
#   -> stage_name="Дізнатися адресу", transitioned_from=stage_phone (роутер перевёл дальше)
```

## Что проверять (чек-лист)
- Условие НЕ выполнено → `transitioned_from=null`, этап тот же, агент повторно просит нужное.
- Условие выполнено → `transitioned_from` = предыдущий этап, `stage_id/stage_name` = новый, ответ соответствует новому этапу.
- Оба пути (А — `/flow`, Б — messages+runs) дают одинаковую смену этапов; в способе Б смотреть `metadata` последнего assistant-сообщения.
- Несколько переходов из одного этапа проверяются по `priority` (меньше — раньше).

## Результат прогона на staging (проверено)
- Способ А: шаг «Привіт» → остался на «телефон» (transitioned_from=null); шаг «Мій номер 0501234567» → перешёл на «адресу» (transitioned_from=stage_phone).
- Способ Б (messages+runs, run `status=completed`): аналогично, `metadata.stage_id` менялся phone→addr, `transitioned_from` проставлялся.
- ИИ-роутер корректно распознаёт условие на естественном языке и переключает этап.

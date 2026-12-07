import json

from flask import request
from itstep_auth_client import AuthClient
from itstep_flask_core.main_app import start_app, app
from itstep_flask_middlewares import auth

from apps.assistants.urls import assistant_blueprint
from apps.celery_tasks.urls import celery_tasks_blueprint
from apps.documents.urls import documents_blueprint
from apps.flows.urls import flows_blueprint
from apps.frontend.urls import frontend_blueprint
from apps.messages.urls import messages_blueprint
from apps.prompts.urls import prompts_blueprint
from apps.runs.urls import runs_blueprint
from apps.threads.urls import threads_blueprint
from celery_service.tasks import trigger_logbook_analyze

app.register_blueprint(assistant_blueprint)
app.register_blueprint(messages_blueprint)
app.register_blueprint(runs_blueprint)
app.register_blueprint(threads_blueprint)
app.register_blueprint(prompts_blueprint)
app.register_blueprint(frontend_blueprint)
app.register_blueprint(celery_tasks_blueprint)
app.register_blueprint(documents_blueprint)
app.register_blueprint(flows_blueprint)


@app.post("/mup-analyze")
@auth.token_required
def trigger_mup_analyze():
    # local : assistant_a77e0ba4-7dd6-4690-84b4-01c98e00b560
    # {
    #     "provider": "gemini",
    #     "model": "gemini-3.1-pro-preview-customtools"
    # }
    task = trigger_logbook_analyze.delay(**{
        "assistant_id": "logbook_mup_work_analyze",
        "messages": [
            "Проаналізуй роботу усіх МУП по усім філіям, та відправ їм рекомендаціїї на пошти."
        ]
    })
    # result = task.get(timeout=1800)

    return ({"result": "Задача поставлена успешно"}, 200)


@app.get("/interface/<assistant_id>")
def get_interface(assistant_id):
    html_template = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Chat Interface</title>
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            margin: 0;
            padding: 20px;
            display: flex;
            flex-direction: column;
            align-items: center;
            min-height: 100vh;
        }
        #chat-container {
            width: 100%;
            max-width: 640px;
            background: #ffffff;
            border-radius: 16px;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
            display: flex;
            flex-direction: column;
            height: 85vh;
            overflow: hidden;
        }
        #header {
            padding: 16px 20px;
            background: linear-gradient(135deg, #5b6ee8 0%, #6a4fb6 100%);
            color: white;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-shrink: 0;
        }
        #header-info {
            display: flex;
            flex-direction: column;
            gap: 2px;
        }
        #header-title {
            font-weight: 600;
            font-size: 1.05em;
        }
        #status {
            font-size: 0.8em;
            opacity: 0.85;
        }
        #messages {
            flex: 1;
            padding: 20px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 10px;
            background: #f7f8fc;
        }
        #messages::-webkit-scrollbar { width: 6px; }
        #messages::-webkit-scrollbar-thumb { background: #d0d4e4; border-radius: 3px; }
        .message {
            padding: 11px 16px;
            border-radius: 16px;
            max-width: 80%;
            word-wrap: break-word;
            line-height: 1.45;
            animation: fadeIn 0.25s ease;
        }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(6px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .user {
            background: linear-gradient(135deg, #5b6ee8, #7c5fd3);
            color: white;
            align-self: flex-end;
            border-bottom-right-radius: 4px;
        }
        .ai {
            background: #ffffff;
            color: #2d3142;
            align-self: flex-start;
            border: 1px solid #e6e8f0;
            border-bottom-left-radius: 4px;
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
        }
        .system {
            background: #fff7e0;
            color: #8a6d1a;
            border: 1px solid #f3e3ae;
            font-size: 0.85em;
            text-align: center;
            align-self: center;
            max-width: 90%;
            border-radius: 20px;
            padding: 7px 16px;
        }
        #input-area {
            display: flex;
            padding: 14px 16px;
            border-top: 1px solid #ecedf4;
            background: #ffffff;
            flex-shrink: 0;
        }
        #input-text {
            flex: 1;
            padding: 12px 16px;
            border: 1px solid #d9dce8;
            border-radius: 24px;
            outline: none;
            font-size: 0.95em;
            background: #f7f8fc;
            transition: border-color 0.2s, box-shadow 0.2s, background 0.2s;
        }
        #input-text:focus {
            border-color: #5b6ee8;
            box-shadow: 0 0 0 3px rgba(91, 110, 232, 0.15);
            background: #ffffff;
        }
        #input-text:disabled { background: #eef0f6; }
        button {
            padding: 0 20px;
            border: none;
            background: linear-gradient(135deg, #5b6ee8, #7c5fd3);
            color: white;
            border-radius: 24px;
            cursor: pointer;
            margin-left: 10px;
            font-size: 0.95em;
            font-weight: 500;
            transition: opacity 0.2s, transform 0.1s;
        }
        button:hover:not(:disabled) { opacity: 0.9; }
        button:active:not(:disabled) { transform: scale(0.97); }
        button:disabled {
            background: #c3c7d6;
            cursor: default;
        }
        #new-chat-btn {
            background: rgba(255, 255, 255, 0.16);
            border: 1px solid rgba(255, 255, 255, 0.35);
            padding: 8px 14px;
            font-size: 0.85em;
        }
        #new-chat-btn:hover:not(:disabled) {
            background: rgba(255, 255, 255, 0.28);
            opacity: 1;
        }
    </style>
</head>
<body>

<div id="chat-container">
    <div id="header">
        <div id="header-info">
            <span id="header-title">AI Ассистент</span>
            <span id="status">Инициализация...</span>
        </div>
        <button id="new-chat-btn" onclick="createNewThread()">Новый чат</button>
    </div>
    <div id="messages"></div>
    <div id="input-area">
        <input type="text" id="input-text" placeholder="Введите сообщение..." disabled>
        <button id="send-btn" onclick="sendMessage()" disabled>Отправить</button>
    </div>
</div>

<script>
    const API_KEY = 'Bearer rvAmBU8wMdBV3iJTX3uU22hNZXNaC4/s+mZloQSmtG7eC9EjbuGZVFMwqUvx/SKZ';
    const ASSISTANT_ID = '{{ASSISTANT_ID_PLACEHOLDER}}';
    const BASE_URL = 'https://assistant.itsrv.xyz';
    const RETRY_COUNT = 3;
    const RETRY_DELAY_MS = 1000;

    let currentThreadId = null;

    const headers = {
        'Authorization': API_KEY,
        'Content-Type': 'application/json'
    };

    async function fetchWithRetry(url, options = {}, retries = RETRY_COUNT, delay = RETRY_DELAY_MS) {
        try {
            return await fetch(url, options);
        } catch (error) {
            if (retries <= 0) throw error;
            await new Promise(resolve => setTimeout(resolve, delay));
            return fetchWithRetry(url, options, retries - 1, delay * 2);
        }
    }

    function appendMessage(role, text) {
        const messagesDiv = document.getElementById('messages');
        const msgDiv = document.createElement('div');
        msgDiv.className = `message ${role}`;
        msgDiv.innerText = text;
        messagesDiv.appendChild(msgDiv);
        messagesDiv.scrollTop = messagesDiv.scrollHeight;
    }

    function setInputState(enabled, statusText) {
        document.getElementById('input-text').disabled = !enabled;
        document.getElementById('send-btn').disabled = !enabled;
        document.getElementById('status').innerText = statusText;
    }

    async function createNewThread() {
        setInputState(false, "Создание чата...");
        document.getElementById('messages').innerHTML = '';

        try {
            const response = await fetchWithRetry(`${BASE_URL}/threads`, {
                method: 'POST',
                headers: { 'Authorization': API_KEY }
            });
            const data = await response.json();

            currentThreadId = data.id || data.thread_id;

            setInputState(true, "Готов к работе");
            appendMessage('system', 'Создан новый пустой диалог.');
        } catch (error) {
            console.error(error);
            setInputState(false, "Ошибка создания чата");
            appendMessage('system', 'Не удалось создать новый чат.');
        }
    }

    async function sendMessage() {
        const inputEl = document.getElementById('input-text');
        const text = inputEl.value.trim();
        if (!text || !currentThreadId) return;

        inputEl.value = '';
        appendMessage('user', text);
        setInputState(false, "ИИ отвечает...");

        try {
            await fetchWithRetry(`${BASE_URL}/threads/${currentThreadId}/messages`, {
                method: 'POST',
                headers: headers,
                body: JSON.stringify({ role: "user", content: text })
            });

            await fetchWithRetry(`${BASE_URL}/threads/${currentThreadId}/runs`, {
                method: 'POST',
                headers: headers,
                body: JSON.stringify({ assistant_id: ASSISTANT_ID })
            });

            await fetchLastMessage();
        } catch (error) {
            console.error(error);
            setInputState(true, "Ошибка запроса");
            appendMessage('system', 'Произошла ошибка при обработке сообщения.');
        }
    }

    async function fetchLastMessage() {
        try {
            const response = await fetchWithRetry(
                `${BASE_URL}/threads/${currentThreadId}/messages?order=desc&limit=1`,
                { method: 'GET', headers: { 'Authorization': API_KEY } }
            );
            const data = await response.json();

            const lastMessage = Array.isArray(data) ? data[0] : (data.data ? data.data[0] : null);

            if (lastMessage && lastMessage.role === 'assistant') {
                let aiText = "";
                if (typeof lastMessage.content === 'string') {
                    aiText = lastMessage.content;
                } else if (Array.isArray(lastMessage.content) && lastMessage.content[0]?.text?.value) {
                    aiText = lastMessage.content[0].text.value;
                } else {
                    aiText = JSON.stringify(lastMessage.content);
                }
                appendMessage('ai', aiText);
            } else {
                appendMessage('system', 'Ответ от ассистента не найден в последнем сообщении.');
            }
        } catch (error) {
            console.error("Ошибка при получении ответа:", error);
            appendMessage('system', 'Не удалось загрузить ответ.');
        } finally {
            setInputState(true, "Готов к работе");
        }
    }

    document.getElementById('input-text').addEventListener('keypress', function (e) {
        if (e.key === 'Enter') {
            sendMessage();
        }
    });

    createNewThread();
</script>

</body>
</html>
"""
    # Безопасно подставляем assistant_id вместо плейсхолдера
    return html_template.replace('{{ASSISTANT_ID_PLACEHOLDER}}', assistant_id)


# def start_services():
#     # 1. Start the Worker
#     worker = subprocess.Popen([
#         'celery', '-A', 'celery_service.celery_service.celery_app', 'worker',
#     ])
#
#     # 2. Start the Beat (Scheduler)
#     beat = subprocess.Popen([
#         'celery', '-A', 'celery_service.celery_service.celery_app', 'beat',
#         '--scheduler', 'celery_sqlalchemy_scheduler.schedulers:DatabaseScheduler',
#     ])
#     return worker, beat


@app.post("/me")
def my_me_view():
    auth_header = request.headers.get("Authorization")

    if not auth_header:
        return {"error": "Authorization header is missing"}, 401

    # Expected format:
    # Authorization: Bearer <token>
    try:
        token = auth_header.split(" ")[1]
    except IndexError:
        return {"error": "Invalid Authorization header"}, 401
    me_data, status = AuthClient().get_me(user_token=token)
    if status != 200:
        return me_data, status
    me_data = json.loads(me_data)
    me_data["rolePerm"] = {
        "90": [
            {
                "-1": [
                    "superadmin"
                ]
            }
        ]
    }
    return json.dumps(me_data), 200


@app.get("/projects/list")
def projects_list_view():
    data = [
        {
            "id": 90,
            "uuid": "32295243-7676-5ff8-93b8-467e778b6790",
            "currency_code": "EUR",
            "language_code": "ru",
            "type": "microservice",
            "name": "Assistant",
            "alias": "assistant",
            "logo": "data:image/png;base64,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",
            "domain": "assistant.itsrv.xyz",
            "is_multilang_branches": 0,
            "is_aggregated": 0,
            "has_admin": 0,
            "has_frontend": 0,
            "languages": [
                {
                    "code": "ru",
                    "native": "\u0420\u0443\u0441\u0441\u043a\u0438\u0439"
                },
                {
                    "code": "uk",
                    "native": "\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430"
                },
                {
                    "code": "en",
                    "native": "English"
                }
            ],
            "branches": []
        }
    ]
    return data, 200


if __name__ == "__main__":
    # start_services()
    start_app(add_admin_panel_urls=True)

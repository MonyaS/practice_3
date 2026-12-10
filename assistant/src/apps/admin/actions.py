from __future__ import annotations

import json

from redis.asyncio import Redis
from starlette.datastructures import FormData

from apps.admin.queries import get_run_by_id
from apps.ai_agent.sql_service import delete_side_effect
from apps.assistants.assistant_class import Assistant
from apps.assistants.sql_service import (
    delete_assistant,
    get_assistants_from_filter,
    update_assistant,
)
from apps.general.request_trace import RequestTrace
from apps.memory.fact_class import Fact
from apps.memory.sql_service import delete_fact
from apps.messages.message_class import Message
from apps.messages.sql_service import delete_feedback, delete_message, update_message
from apps.prompts.prompt_class import Prompt
from apps.prompts.sql_service import (
    delete_prompt,
    delete_prompt_variable,
    get_prompts_from_filters,
    update_prompt,
    upsert_prompt_variable,
)
from apps.runs.chat import execute, guard
from apps.runs.run_class import Run
from apps.runs.sql_service import claim_run_for_resume, delete_run, update_run
from apps.threads.sql_service import (
    delete_thread,
    get_thread_obj_from_id,
    update_thread,
)
from apps.threads.thread_class import Thread

RUN_STATUSES = (
    "queued",
    "in_progress",
    "requires_action",
    "completed",
    "failed",
    "cancelled",
    "expired",
)


class AdminActionError(Exception):
    pass


def required(form: FormData, name: str) -> str:
    value = (form.get(name) or "").strip()
    if not value:
        raise AdminActionError(f"Поле '{name}' є обов'язковим")
    return value


def optional_float(form: FormData, name: str) -> float | None:
    value = (form.get(name) or "").strip()
    return float(value) if value else None


def optional_int(form: FormData, name: str) -> int | None:
    value = (form.get(name) or "").strip()
    return int(value) if value else None


async def create_assistant(form: FormData) -> None:
    provider = required(form, "provider")
    model = required(form, "model")
    tools = [
        name.strip() for name in (form.get("tools") or "").split(",") if name.strip()
    ]
    prompt_text = (form.get("prompt_text") or "").strip()
    prompts = (
        [{"language": form.get("prompt_language") or "uk", "text": prompt_text}]
        if prompt_text
        else []
    )
    await Assistant.create_assistant(
        {
            "provider": provider,
            "model": model,
            "alias": (form.get("alias") or "").strip() or None,
            "name": (form.get("name") or "").strip() or None,
            "description": (form.get("description") or "").strip() or None,
            "temperature": optional_float(form, "temperature") or 1.0,
            "tools": tools,
            "prompts": prompts,
            "metadata": {},
        }
    )


async def edit_assistant(assistant_id: str, form: FormData) -> None:
    await update_assistant(
        assistant_id,
        {
            "name": (form.get("name") or "").strip() or None,
            "alias": (form.get("alias") or "").strip() or None,
            "description": (form.get("description") or "").strip() or None,
            "temperature": optional_float(form, "temperature") or 1.0,
            "max_completion_tokens": optional_int(form, "max_completion_tokens"),
            "rate_limit_per_min": optional_int(form, "rate_limit_per_min"),
            "daily_budget_usd": optional_float(form, "daily_budget_usd"),
        },
    )


async def remove_assistant(assistant_id: str) -> None:
    await delete_assistant(assistant_id)


async def create_prompt(assistant_id: str, form: FormData) -> None:
    language = required(form, "language")
    text = required(form, "text")
    assistant = await Assistant.get_assistant_from_id(assistant_id)
    if not assistant:
        raise AdminActionError("Асистента не знайдено")
    if await get_prompts_from_filters(assistant_id, language):
        raise AdminActionError(f"У цього асистента вже є промпт мовою '{language}'")
    await Prompt.create_prompt(
        {"text": text, "language": language, "metadata": {}}, assistant
    )


async def edit_prompt(assistant_id: str, prompt_id: str, form: FormData) -> None:
    await update_prompt(
        assistant_id,
        prompt_id,
        {"text": required(form, "text"), "language": required(form, "language")},
    )


async def remove_prompt(assistant_id: str, prompt_id: str) -> None:
    prompts, _ = await get_prompts_from_filters(assistant_id)
    if len(prompts) <= 1:
        raise AdminActionError(
            "Не можна видалити останній промпт асистента (залишиться без системних інструкцій)"
        )
    await delete_prompt(assistant_id, prompt_id)


async def upsert_variable(form: FormData) -> None:
    await upsert_prompt_variable(required(form, "name"), required(form, "value"))


async def remove_variable(name: str) -> None:
    await delete_prompt_variable(name)


async def create_thread(form: FormData) -> None:
    user_id = (form.get("user_id") or "").strip()
    await Thread.create_thread({"metadata": {"user_id": user_id} if user_id else {}})


async def edit_thread(thread_id: str, form: FormData) -> None:
    metadata = {}
    for line in (form.get("metadata") or "").splitlines():
        key, _, value = line.partition("=")
        if key.strip():
            metadata[key.strip()] = value.strip()
    await update_thread(thread_id, {"metadata": metadata})


async def remove_thread(thread_id: str) -> None:
    await delete_thread(thread_id)


async def create_message(thread_id: str, form: FormData) -> None:
    if not await get_thread_obj_from_id(thread_id):
        raise AdminActionError("Тред не знайдено")
    role = required(form, "role")
    content = required(form, "content")
    await Message.create_message(
        {"thread_id": thread_id, "role": role, "content": content}
    )


async def edit_message(thread_id: str, message_id: str, form: FormData) -> None:
    await update_message(thread_id, message_id, {"content": required(form, "content")})


async def remove_message(thread_id: str, message_id: str) -> None:
    await delete_message(thread_id, message_id)


async def edit_run_status(run_id: str, form: FormData) -> None:
    status = required(form, "status")
    if status not in RUN_STATUSES:
        raise AdminActionError(f"статус має бути одним із {RUN_STATUSES}")
    run = await get_run_by_id(run_id)
    if not run:
        raise AdminActionError("Ран не знайдено")
    await update_run(run.thread_id, run_id, {"status": status})


async def remove_run(run_id: str) -> None:
    run = await get_run_by_id(run_id)
    if not run:
        raise AdminActionError("Ран не знайдено")
    await delete_run(run.thread_id, run_id)


async def remove_side_effect(idempotency_key: str) -> None:
    await delete_side_effect(idempotency_key)


async def create_fact(form: FormData) -> None:
    await Fact.remember(
        user_id=required(form, "user_id"),
        key=required(form, "key"),
        fact=required(form, "fact"),
        source=form.get("source") or "user",
    )


async def edit_fact(user_id: str, key: str, form: FormData) -> None:
    await Fact.remember(
        user_id=user_id, key=key, fact=required(form, "fact"), source="user"
    )


async def remove_fact(fact_id: int) -> None:
    await delete_fact(fact_id)


async def remove_feedback(feedback_id: int) -> None:
    await delete_feedback(feedback_id)


async def start_chat(form: FormData) -> str:
    """Starts a thread tagged as an admin test-chat, tied to one assistant. Returns the new thread_id."""
    assistant_id = required(form, "assistant_id")
    if not await get_assistants_from_filter(assistant_id=assistant_id):
        raise AdminActionError("Асистента не знайдено")
    thread = await Thread.create_thread(
        {"metadata": {"admin_chat": True, "assistant_id": assistant_id}}
    )
    return thread.thread_id


async def guard_or_raise(redis: Redis, run: Run, route: str):
    """Rate limit + budget guard for the admin test-chat. Returns (assistant, trace) or raises AdminActionError."""
    assistant = await get_assistants_from_filter(
        assistant_id=run.assistant.assistant_id
    )
    if not assistant:
        raise AdminActionError("Асистента не знайдено")
    trace = await RequestTrace.create(
        route, assistant.assistant_id, {"admin_chat": True}
    )
    if blocked := await guard(redis, assistant, trace):
        raise AdminActionError(f"Ліміт: {json.loads(bytes(blocked.body))['error']}")
    return assistant, trace


async def send_chat_message(redis: Redis, thread_id: str, form: FormData) -> None:
    content = required(form, "content")
    thread_row = await get_thread_obj_from_id(thread_id)
    if not thread_row:
        raise AdminActionError("Тред не знайдено")
    assistant_id = (thread_row.meta or {}).get("assistant_id")
    if not assistant_id:
        raise AdminActionError(
            "У цього треда немає прив'язаного асистента (це не тестовий чат)"
        )
    run = await Run.add_run(
        {
            "thread_id": thread_id,
            "assistant_id": assistant_id,
            "additional_messages": [{"role": "user", "content": content}],
        }
    )
    assistant, trace = await guard_or_raise(redis, run, "/admin/chat/{thread_id}/send")
    await execute(redis, assistant, run, trace)


async def confirm_chat_run(redis: Redis, thread_id: str, form: FormData) -> None:
    run_id = required(form, "run_id")
    approve = form.get("approve") == "true"
    run = await Run.get_run_for_execution(thread_id, run_id)
    if not run:
        raise AdminActionError("Ран не знайдено")
    # Guard BEFORE the claim: a blocked request must leave the run in requires_action so it can be retried.
    assistant, trace = await guard_or_raise(
        redis, run, "/admin/chat/{thread_id}/confirm"
    )
    if not await claim_run_for_resume(thread_id, run_id):
        raise AdminActionError("Ран вже підтверджується або не очікує підтвердження")
    await execute(redis, assistant, run, trace, approve=approve)

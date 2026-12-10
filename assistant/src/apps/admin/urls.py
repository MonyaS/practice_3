from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from functools import wraps
from inspect import signature
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from redis.asyncio import Redis
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData

from apps.admin import actions, auth, queries
from apps.admin.actions import AdminActionError
from apps.admin.deps import form_data
from apps.ai_agent.mcp_client import mcp_client
from apps.ai_agent.tools.utils import LOCAL_TOOLS
from apps.general.redis_client import get_redis
from apps.prompts.sql_service import list_prompt_variables

admin_router = APIRouter(
    include_in_schema=False, dependencies=[Depends(auth.basic_auth_required)]
)

DEFAULT_LIMIT = 50

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

Form = Annotated[FormData, Depends(form_data)]
Limit = Annotated[int, Query()]


def relative_url_for(request: Request) -> dict[str, Callable[..., str]]:
    """Templates link by path only: an absolute `url_for` would carry the wrong scheme/host behind a proxy."""

    def url_for(name: str, **path_params: str | int) -> str:
        return str(request.app.url_path_for(name, **path_params))

    return {"url_for": url_for}


def format_timestamp(value: int | None) -> str:
    if not value:
        return "-"
    return datetime.fromtimestamp(value, tz=UTC).strftime("%Y-%m-%d %H:%M:%S")


def format_tool_names(tools: list[dict | str] | None) -> str:
    """Assistant/run `tools` are either plain names or OpenAI-shaped dicts
    ({"type": "function", "function": {"name": ...}}) — both are valid for the assistant API."""
    if not tools:
        return "-"
    return ", ".join(
        tool
        if isinstance(tool, str)
        else tool.get("function", {}).get("name", tool.get("type", "?"))
        for tool in tools
    )


templates.env.filters["ts"] = format_timestamp
templates.env.filters["tool_names"] = format_tool_names


async def available_tools() -> tuple[list[dict[str, str]], str | None]:
    """Local tools plus a freshly-fetched MCP tool list, for the create/edit tool picker.
    Returns (tools, error) — on MCP failure the picker still shows local tools instead of 500ing."""
    tools = [
        {"name": name, "description": tool.description or ""}
        for name, tool in LOCAL_TOOLS.items()
    ]
    try:
        mcp_tools = await run_in_threadpool(mcp_client.get_tools)
    except Exception as e:  # MCP down/unreachable — picker still works with local tools only
        return tools, str(e)
    tools += [{"name": t.name, "description": t.description or ""} for t in mcp_tools]
    return tools, None


def render(
    request: Request, template: str, status_code: int = 200, **context: object
) -> HTMLResponse:
    context.update(relative_url_for(request))
    return templates.TemplateResponse(
        request, template, context, status_code=status_code
    )


def not_found(request: Request, kind: str, object_id: str) -> HTMLResponse:
    return render(request, "admin/not_found.html", 404, kind=kind, id=object_id)


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=302)


def with_error_redirect(
    fallback_endpoint: str, *url_params: str
) -> Callable[[Callable[..., Awaitable[None]]], Callable[..., Awaitable[Response]]]:
    """POST handlers only mutate and redirect; on failure, bounce back with `?error=` instead of
    duplicating the GET handler's render call to show the same page with a message.
    The fallback URL is only used when there's no Referer header (e.g. a bookmarked form post);
    `url_params` name the view kwargs that `fallback_endpoint`'s route needs (thread_id, ...).
    Handlers must declare a `request: Request` parameter."""

    def decorator(
        func: Callable[..., Awaitable[None]],
    ) -> Callable[..., Awaitable[Response]]:
        @wraps(func)
        async def wrapper(*args: object, **kwargs: object) -> Response:
            request = kwargs["request"]
            assert isinstance(request, Request)
            target = request.headers.get("referer") or str(
                request.app.url_path_for(
                    fallback_endpoint, **{name: kwargs[name] for name in url_params}
                )
            )
            try:
                await func(*args, **kwargs)
            except (AdminActionError, ValueError) as e:
                sep = "&" if "?" in target else "?"
                return redirect(f"{target}{sep}error={quote(str(e))}")
            return redirect(target)

        # FastAPI reads the signature of the wrapped handler; its `-> None` is not the response type
        wrapper.__signature__ = signature(func).replace(return_annotation=Response)  # type: ignore[attr-defined]
        return wrapper

    return decorator


@admin_router.get("/admin")
async def admin_index(request: Request) -> HTMLResponse:
    return render(request, "admin/index.html", counts=await queries.counts())


# --- Assistants ---------------------------------------------------------


@admin_router.get("/admin/assistants")
async def admin_assistants(
    request: Request, limit: Limit = DEFAULT_LIMIT
) -> HTMLResponse:
    return render(
        request,
        "admin/assistants.html",
        assistants=await queries.recent_assistants(limit),
    )


@admin_router.get("/admin/assistants/new")
async def admin_assistant_new(request: Request) -> HTMLResponse:
    tools, mcp_error = await available_tools()
    return render(request, "admin/assistant_new.html", tools=tools, mcp_error=mcp_error)


@admin_router.post("/admin/assistants")
async def admin_create_assistant(request: Request, form: Form) -> Response:
    # Asymmetric redirect (unlike with_error_redirect): the create form lives on its own page,
    # so success should land on the list (to see the new row), not back on an empty form.
    new_url = str(request.app.url_path_for("admin_assistant_new"))
    try:
        await actions.create_assistant(form)
    except (AdminActionError, ValueError) as e:
        return redirect(f"{new_url}?error={quote(str(e))}")
    return redirect(str(request.app.url_path_for("admin_assistants")))


@admin_router.get("/admin/assistants/{assistant_id}/edit")
async def admin_assistant_edit(request: Request, assistant_id: str) -> HTMLResponse:
    assistant = await queries.get_assistant(assistant_id)
    if not assistant:
        return not_found(request, "Assistant", assistant_id)
    tools, mcp_error = await available_tools()
    return render(
        request,
        "admin/assistant_edit.html",
        assistant=assistant,
        tools=tools,
        mcp_error=mcp_error,
    )


@admin_router.post("/admin/assistants/{assistant_id}")
@with_error_redirect("admin_assistant_edit", "assistant_id")
async def admin_edit_assistant(request: Request, form: Form, assistant_id: str) -> None:
    await actions.edit_assistant(assistant_id, form)


@admin_router.post("/admin/assistants/{assistant_id}/delete")
@with_error_redirect("admin_assistants")
async def admin_delete_assistant(request: Request, assistant_id: str) -> None:
    await actions.remove_assistant(assistant_id)


@admin_router.get("/admin/assistants/{assistant_id}/prompts")
async def admin_assistant_prompts(request: Request, assistant_id: str) -> HTMLResponse:
    assistant = await queries.get_assistant(assistant_id)
    if not assistant:
        return not_found(request, "Assistant", assistant_id)
    return render(request, "admin/assistant_prompts.html", assistant=assistant)


@admin_router.post("/admin/assistants/{assistant_id}/prompts")
@with_error_redirect("admin_assistant_prompts", "assistant_id")
async def admin_create_prompt(request: Request, form: Form, assistant_id: str) -> None:
    await actions.create_prompt(assistant_id, form)


@admin_router.post("/admin/assistants/{assistant_id}/prompts/{prompt_id}")
@with_error_redirect("admin_assistant_prompts", "assistant_id")
async def admin_edit_prompt(
    request: Request, form: Form, assistant_id: str, prompt_id: str
) -> None:
    await actions.edit_prompt(assistant_id, prompt_id, form)


@admin_router.post("/admin/assistants/{assistant_id}/prompts/{prompt_id}/delete")
@with_error_redirect("admin_assistant_prompts", "assistant_id")
async def admin_delete_prompt(
    request: Request, assistant_id: str, prompt_id: str
) -> None:
    await actions.remove_prompt(assistant_id, prompt_id)


# --- Prompt variables (global {placeholder} defaults, not tied to an assistant) ---


@admin_router.get("/admin/prompt-variables")
async def admin_prompt_variables(request: Request) -> HTMLResponse:
    return render(
        request, "admin/prompt_variables.html", variables=await list_prompt_variables()
    )


@admin_router.post("/admin/prompt-variables")
@with_error_redirect("admin_prompt_variables")
async def admin_upsert_prompt_variable(request: Request, form: Form) -> None:
    await actions.upsert_variable(form)


@admin_router.post("/admin/prompt-variables/{name}/delete")
@with_error_redirect("admin_prompt_variables")
async def admin_delete_prompt_variable(request: Request, name: str) -> None:
    await actions.remove_variable(name)


# --- Threads -------------------------------------------------------------


@admin_router.get("/admin/threads")
async def admin_threads(request: Request, limit: Limit = DEFAULT_LIMIT) -> HTMLResponse:
    return render(
        request, "admin/threads.html", threads=await queries.recent_threads(limit)
    )


@admin_router.post("/admin/threads")
@with_error_redirect("admin_threads")
async def admin_create_thread(request: Request, form: Form) -> None:
    await actions.create_thread(form)


@admin_router.get("/admin/threads/{thread_id}")
async def admin_thread_detail(request: Request, thread_id: str) -> HTMLResponse:
    thread, messages, runs = await queries.thread_detail(thread_id)
    if not thread:
        return not_found(request, "Thread", thread_id)
    return render(
        request,
        "admin/thread_detail.html",
        thread=thread,
        messages=messages,
        runs=runs,
        run_statuses=actions.RUN_STATUSES,
        display_body=queries.display_body,
    )


@admin_router.post("/admin/threads/{thread_id}")
@with_error_redirect("admin_thread_detail", "thread_id")
async def admin_edit_thread(request: Request, form: Form, thread_id: str) -> None:
    await actions.edit_thread(thread_id, form)


@admin_router.post("/admin/threads/{thread_id}/delete")
async def admin_delete_thread(request: Request, thread_id: str) -> RedirectResponse:
    threads_url = request.app.url_path_for("admin_threads")
    try:
        await actions.remove_thread(thread_id)
    except (AdminActionError, ValueError) as e:
        return redirect(f"{threads_url}?error={quote(str(e))}")
    # the page we came from (the thread's own detail page) no longer exists
    return redirect(str(threads_url))


@admin_router.post("/admin/threads/{thread_id}/messages")
@with_error_redirect("admin_thread_detail", "thread_id")
async def admin_create_message(request: Request, form: Form, thread_id: str) -> None:
    await actions.create_message(thread_id, form)


@admin_router.post("/admin/threads/{thread_id}/messages/{message_id}")
@with_error_redirect("admin_thread_detail", "thread_id")
async def admin_edit_message(
    request: Request, form: Form, thread_id: str, message_id: str
) -> None:
    await actions.edit_message(thread_id, message_id, form)


@admin_router.post("/admin/threads/{thread_id}/messages/{message_id}/delete")
@with_error_redirect("admin_thread_detail", "thread_id")
async def admin_delete_message(
    request: Request, thread_id: str, message_id: str
) -> None:
    await actions.remove_message(thread_id, message_id)


# --- Runs (listed standalone and inline on the thread page) -------------


@admin_router.get("/admin/runs")
async def admin_runs(request: Request, limit: Limit = DEFAULT_LIMIT) -> HTMLResponse:
    return render(
        request,
        "admin/runs.html",
        runs=await queries.recent_runs(limit),
        run_statuses=actions.RUN_STATUSES,
    )


@admin_router.post("/admin/runs/{run_id}")
@with_error_redirect("admin_runs")
async def admin_edit_run(request: Request, form: Form, run_id: str) -> None:
    await actions.edit_run_status(run_id, form)


@admin_router.post("/admin/runs/{run_id}/delete")
@with_error_redirect("admin_runs")
async def admin_delete_run(request: Request, run_id: str) -> None:
    await actions.remove_run(run_id)


# --- Side effects (delete-only: it's the idempotency log, not a resource) -


@admin_router.get("/admin/side-effects")
async def admin_side_effects(
    request: Request, limit: Limit = DEFAULT_LIMIT
) -> HTMLResponse:
    return render(
        request,
        "admin/side_effects.html",
        rows=await queries.recent_side_effects(limit),
    )


@admin_router.post("/admin/side-effects/{idempotency_key}/delete")
@with_error_redirect("admin_side_effects")
async def admin_delete_side_effect(request: Request, idempotency_key: str) -> None:
    await actions.remove_side_effect(idempotency_key)


# --- Facts ---------------------------------------------------------------


@admin_router.get("/admin/facts")
async def admin_facts(request: Request, limit: Limit = DEFAULT_LIMIT) -> HTMLResponse:
    return render(request, "admin/facts.html", facts=await queries.recent_facts(limit))


@admin_router.post("/admin/facts")
@with_error_redirect("admin_facts")
async def admin_create_fact(request: Request, form: Form) -> None:
    await actions.create_fact(form)


@admin_router.post("/admin/facts/{fact_id:int}/delete")
@with_error_redirect("admin_facts")
async def admin_delete_fact(request: Request, fact_id: int) -> None:
    await actions.remove_fact(fact_id)


@admin_router.post("/admin/facts/{user_id}/{key}")
@with_error_redirect("admin_facts")
async def admin_edit_fact(request: Request, form: Form, user_id: str, key: str) -> None:
    await actions.edit_fact(user_id, key, form)


# --- Test chat (talk to a real assistant through the real run pipeline) --


@admin_router.get("/admin/chat")
async def admin_chat_index(
    request: Request, limit: Limit = DEFAULT_LIMIT
) -> HTMLResponse:
    return render(
        request,
        "admin/chat_index.html",
        assistants=await queries.assistants_for_select(),
        threads=await queries.chat_threads(limit),
    )


@admin_router.post("/admin/chat")
async def admin_start_chat(request: Request, form: Form) -> RedirectResponse:
    try:
        thread_id = await actions.start_chat(form)
    except (AdminActionError, ValueError) as e:
        return redirect(
            f"{request.app.url_path_for('admin_chat_index')}?error={quote(str(e))}"
        )
    return redirect(
        str(request.app.url_path_for("admin_chat_thread", thread_id=thread_id))
    )


@admin_router.get("/admin/chat/{thread_id}")
async def admin_chat_thread(request: Request, thread_id: str) -> HTMLResponse:
    thread, messages, _runs = await queries.thread_detail(thread_id)
    if not thread or not (thread.meta or {}).get("admin_chat"):
        return not_found(request, "Chat", thread_id)
    return render(
        request,
        "admin/chat_thread.html",
        thread=thread,
        messages=messages,
        pending=await queries.pending_run(thread_id),
        display_body=queries.display_body,
    )


@admin_router.post("/admin/chat/{thread_id}/send")
@with_error_redirect("admin_chat_thread", "thread_id")
async def admin_send_chat_message(
    request: Request,
    form: Form,
    thread_id: str,
    redis: Annotated[Redis, Depends(get_redis)],
) -> None:
    await actions.send_chat_message(redis, thread_id, form)


@admin_router.post("/admin/chat/{thread_id}/confirm")
@with_error_redirect("admin_chat_thread", "thread_id")
async def admin_confirm_chat_run(
    request: Request,
    form: Form,
    thread_id: str,
    redis: Annotated[Redis, Depends(get_redis)],
) -> None:
    await actions.confirm_chat_run(redis, thread_id, form)


# --- Feedback (delete-only: it's a historical record, not an editable resource) -


@admin_router.get("/admin/feedback")
async def admin_feedback(
    request: Request, limit: Limit = DEFAULT_LIMIT
) -> HTMLResponse:
    return render(
        request, "admin/feedback.html", rows=await queries.recent_feedback(limit)
    )


@admin_router.post("/admin/feedback/{feedback_id:int}/delete")
@with_error_redirect("admin_feedback")
async def admin_delete_feedback(request: Request, feedback_id: int) -> None:
    await actions.remove_feedback(feedback_id)

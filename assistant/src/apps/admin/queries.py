from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from sql_services.models import (
    AssistantModel,
    MessageFeedbackModel,
    MessageModel,
    RunModel,
    Session,
    SideEffectLogModel,
    ThreadModel,
    UserFactModel,
)


async def counts() -> dict[str, int]:
    async with Session() as session:
        return {
            "assistants": await session.scalar(
                select(func.count(AssistantModel.assistant_id))
            ),
            "threads": await session.scalar(select(func.count(ThreadModel.thread_id))),
            "runs": await session.scalar(select(func.count(RunModel.run_id))),
            "side_effects": await session.scalar(
                select(func.count(SideEffectLogModel.idempotency_key))
            ),
            "facts": await session.scalar(select(func.count(UserFactModel.id))),
            "feedback": await session.scalar(
                select(func.count(MessageFeedbackModel.id))
            ),
        }


async def recent_assistants(limit: int) -> list[AssistantModel]:
    async with Session() as session:
        result = await session.execute(
            select(AssistantModel)
            .options(joinedload(AssistantModel.prompts))
            .order_by(AssistantModel.created_at.desc())
            .limit(limit)
        )
        return list(result.unique().scalars().all())


async def recent_threads(limit: int) -> list[ThreadModel]:
    async with Session() as session:
        result = await session.execute(
            select(ThreadModel).order_by(ThreadModel.created_at.desc()).limit(limit)
        )
        return list(result.scalars().all())


async def get_assistant(assistant_id: str) -> AssistantModel | None:
    async with Session() as session:
        result = await session.execute(
            select(AssistantModel)
            .options(joinedload(AssistantModel.prompts))
            .where(AssistantModel.assistant_id == assistant_id)
        )
        return result.unique().scalars().first()


async def get_run_by_id(run_id: str) -> RunModel | None:
    async with Session() as session:
        return await session.scalar(select(RunModel).where(RunModel.run_id == run_id))


async def recent_runs(limit: int) -> list[RunModel]:
    async with Session() as session:
        result = await session.execute(
            select(RunModel)
            .options(joinedload(RunModel.assistant))
            .order_by(RunModel.created_at.desc())
            .limit(limit)
        )
        return list(result.unique().scalars().all())


async def thread_detail(
    thread_id: str,
) -> tuple[ThreadModel | None, list[MessageModel], list[RunModel]]:
    async with Session() as session:
        thread = await session.scalar(
            select(ThreadModel).where(ThreadModel.thread_id == thread_id)
        )
        if not thread:
            return None, [], []
        messages = (
            (
                await session.execute(
                    select(MessageModel)
                    .where(MessageModel.thread_id == thread_id)
                    .order_by(MessageModel.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        runs = (
            (
                await session.execute(
                    select(RunModel)
                    .where(RunModel.thread_id == thread_id)
                    .order_by(RunModel.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return thread, list(messages), list(runs)


async def assistants_for_select() -> list[AssistantModel]:
    async with Session() as session:
        result = await session.execute(
            select(AssistantModel).order_by(AssistantModel.created_at.desc())
        )
        return list(result.scalars().all())


async def chat_threads(limit: int) -> list[ThreadModel]:
    """Threads started from the admin test-chat (tagged via metadata.admin_chat). Scans the most
    recent threads in Python since filtering by a JSON column isn't portable across SQLite/MySQL
    here; fine at admin-tool scale."""
    async with Session() as session:
        result = await session.execute(
            select(ThreadModel).order_by(ThreadModel.created_at.desc()).limit(500)
        )
        rows = result.scalars().all()
        return [t for t in rows if (t.meta or {}).get("admin_chat")][:limit]


async def pending_run(thread_id: str) -> RunModel | None:
    async with Session() as session:
        result = await session.execute(
            select(RunModel)
            .where(
                RunModel.thread_id == thread_id, RunModel.status == "requires_action"
            )
            .order_by(RunModel.created_at.desc())
        )
        return result.scalars().first()


async def recent_side_effects(limit: int) -> list[SideEffectLogModel]:
    async with Session() as session:
        result = await session.execute(
            select(SideEffectLogModel)
            .order_by(SideEffectLogModel.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())


async def recent_facts(limit: int) -> list[UserFactModel]:
    async with Session() as session:
        result = await session.execute(
            select(UserFactModel).order_by(UserFactModel.created_at.desc()).limit(limit)
        )
        return list(result.scalars().all())


async def recent_feedback(
    limit: int,
) -> list[tuple[MessageFeedbackModel, MessageModel]]:
    """MessageFeedbackModel has no ORM relationship to MessageModel (plain FK column), so the
    join is explicit here to also show the thread the rated message belongs to."""
    async with Session() as session:
        result = await session.execute(
            select(MessageFeedbackModel, MessageModel)
            .join(
                MessageModel, MessageFeedbackModel.message_id == MessageModel.message_id
            )
            .order_by(MessageFeedbackModel.created_at.desc())
            .limit(limit)
        )
        return [(f, m) for f, m in result.all()]


def display_body(role: str, content: str, meta: dict | None) -> str:
    """Messages are stored as plain text (user / plain assistant) or as JSON envelopes
    (tool calls, tool results) per `apps.ai_agent.message_codec.message_to_row`."""
    try:
        if role == "tool":
            output = json.loads(content).get("output")
            return (
                output
                if isinstance(output, str)
                else json.dumps(output, ensure_ascii=False, indent=2)
            )
        if (
            role == "assistant"
            and isinstance(meta, dict)
            and meta.get("type") == "tool_call"
        ):
            data = json.loads(content)
            calls = ", ".join(
                call.get("name", "?") for call in data.get("tool_calls", [])
            )
            text = data.get("content") or ""
            return f"{text}\n[tool_calls: {calls}]".strip()
    except (json.JSONDecodeError, AttributeError):
        pass
    return content

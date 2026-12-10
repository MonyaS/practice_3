from __future__ import annotations

import asyncio

import pytest
from helpers import (
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    thread_rows,
)
from sqlalchemy import delete, func, select

from apps.ai_agent.sql_service import add_side_effect, get_side_effect
from apps.messages.sql_service import add_feedback, delete_message, get_message_by_id
from apps.threads.sql_service import delete_thread, get_thread_obj_from_id
from sql_services.models import (
    MessageFeedbackModel,
    MessageModel,
    RunModel,
    Session,
    engine,
)


async def set_foreign_keys(state: str) -> None:
    async with engine.connect() as conn:
        await conn.exec_driver_sql(f"PRAGMA foreign_keys={state}")


@pytest.fixture
def foreign_keys_on():
    """SQLite ignores FKs by default; MySQL enforces them. The test engine shares one connection (StaticPool)."""
    asyncio.run(set_foreign_keys("ON"))
    yield
    asyncio.run(set_foreign_keys("OFF"))


async def feedback_count() -> int:
    async with Session() as session:
        return await session.scalar(select(func.count(MessageFeedbackModel.id)))


async def drop_messages_and_runs() -> None:
    # the thread still has runs/messages referencing it, drop those first: only side_effect_log is under test here
    async with Session() as session:
        await session.execute(delete(MessageModel))
        await session.execute(delete(RunModel))
        await session.commit()


def test_deleting_message_and_thread_cascades_to_feedback_and_side_effect_log(
    client, auth, agent_env, foreign_keys_on
):
    agent_env.model = scripted(answer("hi"))
    thread_id = make_thread(client, auth)
    run_agent(client, auth, thread_id, make_assistant(client, auth))
    message_id = thread_rows(client, auth, thread_id)[-1]["id"]
    asyncio.run(add_feedback(message_id, "good", None))
    asyncio.run(add_side_effect("key1", thread_id, "send_money", {"to": "bob"}, "sent"))

    assert asyncio.run(delete_message(thread_id, message_id))
    assert asyncio.run(get_message_by_id(message_id)) is None
    assert asyncio.run(feedback_count()) == 0

    asyncio.run(drop_messages_and_runs())
    asyncio.run(delete_thread(thread_id))
    assert asyncio.run(get_thread_obj_from_id(thread_id)) is None
    assert asyncio.run(get_side_effect("key1")) is None

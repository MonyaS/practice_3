from __future__ import annotations

import pytest
from helpers import (
    answer,
    make_assistant,
    make_thread,
    run_agent,
    scripted,
    thread_rows,
)

from apps.ai_agent.sql_service import add_side_effect, get_side_effect
from apps.messages.sql_service import add_feedback, delete_message, get_message_by_id
from apps.threads.sql_service import delete_thread, get_thread_obj_from_id
from sql_services.models import MessageFeedbackModel, Session, engine


@pytest.fixture
def foreign_keys_on():
    """SQLite ignores FKs by default; MySQL enforces them. The test engine shares one connection (StaticPool)."""
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    yield
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")


def test_deleting_message_and_thread_cascades_to_feedback_and_side_effect_log(
    client, auth, agent_env, foreign_keys_on
):
    agent_env.model = scripted(answer("hi"))
    thread_id = make_thread(client, auth)
    run_agent(client, auth, thread_id, make_assistant(client, auth))
    message_id = thread_rows(client, auth, thread_id)[-1]["id"]
    add_feedback(message_id, "good", None)
    add_side_effect("key1", thread_id, "send_money", {"to": "bob"}, "sent")

    assert delete_message(thread_id, message_id)
    assert get_message_by_id(message_id) is None
    with Session() as session:
        assert session.query(MessageFeedbackModel).count() == 0

    # the thread still has runs/messages referencing it, drop those first: only side_effect_log is under test here
    with Session() as session:
        from sql_services.models import MessageModel, RunModel

        session.query(MessageModel).delete()
        session.query(RunModel).delete()
        session.commit()
    delete_thread(thread_id)
    assert get_thread_obj_from_id(thread_id) is None
    assert get_side_effect("key1") is None

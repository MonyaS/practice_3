"""Unit-test setup: in-memory SQLite, a known auth token, traces in a tmp dir.

The env is set before `config` / `sql_services.models` are imported anywhere (they read it at import time).
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import ClassVar

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AUTHORIZATION_TOKEN"] = "test-token"
os.environ["TRACE_DIR"] = tempfile.mkdtemp(prefix="assistant-traces-")
os.environ["FAULTS"] = ""

src = str(Path(__file__).resolve().parent.parent)
if src not in sys.path:
    sys.path.insert(0, src)

import pytest


@pytest.fixture(scope="session", autouse=True)
def dispose_engine():
    """The aiosqlite worker thread is non-daemon: close the shared connection or pytest never exits."""
    yield
    import asyncio

    from sql_services.models import engine

    asyncio.run(engine.dispose())


@pytest.fixture(autouse=True)
def clean_db():
    import asyncio

    from sql_services.models import Base, engine

    async def reset() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(reset())
    yield


@pytest.fixture(autouse=True)
def redis():
    """Every test gets its own empty fake Redis through `dependency_overrides[get_redis]` (no network)."""
    from fakeredis import FakeAsyncRedis, FakeServer

    from app import app
    from apps.general.redis_client import get_redis

    fake = FakeAsyncRedis(server=FakeServer(), decode_responses=True)
    app.dependency_overrides[get_redis] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_redis, None)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app import app

    return TestClient(app, follow_redirects=False)


@pytest.fixture
def auth():
    return {"Authorization": "Bearer test-token"}


@pytest.fixture
def agent_env(monkeypatch):
    """Patch the model and the MCP tools of LLMAgent: `env.model = scripted(...)`, `env.tools = [...]`."""

    class Env:
        model = None
        tools: ClassVar[list] = []

    env = Env()
    import apps.ai_agent.ai_agent_class as agent_module

    monkeypatch.setattr(agent_module, "build_chat_model", lambda *a, **k: env.model)
    monkeypatch.setattr(
        agent_module, "get_tools_for_assistant", lambda assistant: list(env.tools)
    )
    return env

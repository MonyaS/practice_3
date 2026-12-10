from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import registry, relationship, sessionmaker
from sqlalchemy.orm.decl_api import DeclarativeMeta

from config import DATABASE_URL

ASYNC_DRIVERS = {
    "mysql+pymysql": "mysql+aiomysql",
    "mysql": "mysql+aiomysql",
    "sqlite": "sqlite+aiosqlite",
}


def async_database_url(url: str) -> str:
    """DATABASE_URL names the sync driver (alembic uses it as is); the service itself talks to the DB async."""
    scheme, sep, rest = url.partition("://")
    return f"{ASYNC_DRIVERS.get(scheme, scheme)}{sep}{rest}"


if DATABASE_URL.startswith("sqlite"):
    from sqlalchemy.pool import StaticPool

    # SQLite (tests only): one shared in-memory connection, usable from any event loop.
    engine = create_async_engine(
        async_database_url(DATABASE_URL),
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
else:
    engine = create_async_engine(
        async_database_url(DATABASE_URL),
        # pool_pre_ping=True is broken on SQLAlchemy 1.4 + aiomysql: the dialect's ping() wrapper
        # requires a positional `reconnect` arg the pool never passes (fixed only in SQLAlchemy 2.x,
        # which this app can't use yet). pool_recycle covers the stale-connection case instead.
        pool_recycle=1800,
        pool_size=5,
        max_overflow=10,
        connect_args={"connect_timeout": 10},
    )
mapper_registry = registry()


class Base(metaclass=DeclarativeMeta):
    """Typed equivalent of declarative_base() (which is untyped in SQLAlchemy 1.4)."""

    __abstract__ = True
    registry = mapper_registry
    metadata = mapper_registry.metadata


class AssistantModel(Base):
    __tablename__ = "assistants"

    assistant_id = Column(String(50), primary_key=True)
    alias = Column(String(50), nullable=True, unique=True)
    created_at = Column(Integer, nullable=False)
    name = Column(String(256), nullable=True)
    description = Column(String(512), nullable=True)
    provider = Column(String(50), nullable=False)
    model = Column(String(50), nullable=False)
    tools = Column(JSON, nullable=True)
    meta = Column("metadata", JSON)
    top_p = Column(Float, default=1.0)
    temperature = Column(Float, default=1.0)
    response_format = Column(String(36), default="auto")
    # Ceiling on the model's output tokens for THIS assistant. NULL = use the service
    # default. Needed for reasoning models: they spend output tokens on thinking, so a
    # single shared ceiling leaves them no room to write the answer (CRM-5510).
    max_completion_tokens = Column(Integer, nullable=True)
    # Per-assistant gateway limits. NULL = use RATE_LIMIT_PER_MIN / DAILY_BUDGET_USD from env.
    rate_limit_per_min = Column(Integer, nullable=True)
    daily_budget_usd = Column(Float, nullable=True)
    # Relationships

    messages = relationship("MessageModel", back_populates="assistant")
    runs = relationship("RunModel", back_populates="assistant")

    prompts = relationship("PromptModel", back_populates="assistant")


class PromptModel(Base):
    __tablename__ = "prompts"

    prompt_id = Column(String(50), primary_key=True)
    prompt = Column(Text, nullable=False)
    language = Column(String(20), nullable=False)
    assistant_id = Column(String(50), ForeignKey("assistants.assistant_id"))
    meta = Column("metadata", JSON)
    # Relations
    assistant = relationship("AssistantModel", back_populates="prompts")

    def to_dict(self):
        return {
            "id": self.prompt_id,
            "object": "assistant.prompt",
            "assistant_id": self.assistant_id,
            "text": self.prompt,
            "language": self.language,
            "metadata": self.meta,
        }


class ThreadModel(Base):
    __tablename__ = "threads"

    thread_id = Column(String(50), primary_key=True)
    created_at = Column(Integer, nullable=False)
    meta = Column("metadata", JSON)
    tool_resources = Column(JSON, nullable=True)
    # Relationships
    messages = relationship("MessageModel", back_populates="thread")
    runs = relationship("RunModel", back_populates="thread")


class RunModel(Base):
    __tablename__ = "runs"

    created_at = Column(Integer, nullable=False)

    run_id = Column(String(50), primary_key=True)
    assistant_id = Column(String(50), ForeignKey("assistants.assistant_id"))
    thread_id = Column(String(50), ForeignKey("threads.thread_id"))

    status = Column(String(50), nullable=False)
    started_at = Column(Integer, nullable=True)
    expires_at = Column(Integer, nullable=True)
    cancelled_at = Column(Integer, nullable=True)
    failed_at = Column(Integer, nullable=True)
    completed_at = Column(Integer, nullable=True)
    last_error = Column(JSON, nullable=True)

    model = Column(String(50), nullable=True)
    instructions = Column(Text, nullable=True)
    language = Column(String(20), nullable=False)
    tools = Column(JSON, nullable=True)
    meta = Column("metadata", JSON)
    incomplete_details = Column(JSON, nullable=True)
    usage = Column(JSON, nullable=True)
    stream = Column(Boolean, default=False)
    temperature = Column(Float, default=1.0)
    top_p = Column(Float, default=1.0)
    max_prompt_tokens = Column(Integer, nullable=True)
    max_completion_tokens = Column(Integer, nullable=True)
    truncation_strategy = Column(JSON, nullable=True)
    response_format = Column(String(25), default="auto")
    tool_choice = Column(JSON, default="auto")
    parallel_tool_calls = Column(Boolean, default=False)

    reasoning_effort = Column(String(50), default="auto")

    # Relationships
    assistant = relationship("AssistantModel", back_populates="runs")
    thread = relationship("ThreadModel", back_populates="runs")
    messages = relationship("MessageModel", back_populates="run")


class MessageModel(Base):
    __tablename__ = "messages"

    message_id = Column(String(50), primary_key=True)
    created_at = Column(Integer, nullable=False)

    thread_id = Column(String(50), ForeignKey("threads.thread_id"))
    assistant_id = Column(
        String(50), ForeignKey("assistants.assistant_id"), nullable=True
    )
    run_id = Column(String(50), ForeignKey("runs.run_id"), nullable=True)

    role = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    attachments = Column(
        Text, nullable=True
    )  # dead column: attachments were removed, kept to avoid ALTER
    meta = Column("metadata", JSON)
    tool_resources = Column(Text, nullable=True)
    # Relationships
    thread = relationship("ThreadModel", back_populates="messages")
    assistant = relationship("AssistantModel", back_populates="messages")
    run = relationship("RunModel", back_populates="messages")


class PromptVariableModel(Base):
    __tablename__ = "prompt_variables"

    name = Column(String(100), primary_key=True)
    value = Column(Text, nullable=False)

    def to_dict(self):
        return {
            "object": "prompt.variable",
            "name": self.name,
            "value": self.value,
        }


class SideEffectLogModel(Base):
    __tablename__ = "side_effect_log"

    idempotency_key = Column(String(64), primary_key=True)
    thread_id = Column(
        String(50), ForeignKey("threads.thread_id", ondelete="CASCADE"), nullable=True
    )
    tool_name = Column(String(100), nullable=False)
    args = Column(JSON, nullable=True)
    result = Column(Text, nullable=True)
    created_at = Column(Integer, nullable=False)


class UserFactModel(Base):
    __tablename__ = "user_facts"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_user_facts_user_key"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(100), nullable=False, index=True)
    key = Column(String(100), nullable=False)
    fact = Column(Text, nullable=False)
    source = Column(String(20), nullable=False)  # user | feedback
    created_at = Column(Integer, nullable=False)
    expires_at = Column(Integer, nullable=False)


class MessageFeedbackModel(Base):
    __tablename__ = "message_feedback"

    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(
        String(50),
        ForeignKey("messages.message_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rating = Column(String(8), nullable=False)
    correction = Column(Text, nullable=True)
    created_at = Column(Integer, nullable=False)


# expire_on_commit=False: rows returned after a commit stay readable once the session is closed.
Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

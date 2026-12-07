from datetime import datetime

from sqlalchemy import create_engine, Column, String, Integer, \
    Boolean, ForeignKey, Text, JSON, Float, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.orm import sessionmaker

from config import DB_USERNAME, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME
from celery_sqlalchemy_scheduler.models import ModelBase
# MySQL setup
MYSQL_URI = f"mysql+pymysql://{DB_USERNAME}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(
    MYSQL_URI,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=5,
    max_overflow=10,
    connect_args={"connect_timeout": 10},
)
Base = declarative_base()


class AssistantModel(Base):
    __tablename__ = "assistants"

    assistant_id = Column(String(50), primary_key=True)
    alias = Column(String(50), nullable=True, unique=True)
    parent_id = Column(String(50), ForeignKey("assistants.assistant_id"), nullable=True)
    created_at = Column(Integer, nullable=False)
    name = Column(String(256), nullable=True)
    description = Column(String(512), nullable=True)
    provider = Column(String(50), nullable=False)
    model = Column(String(50), nullable=False)
    # instructions = Column(Text, nullable=True)
    tools = Column(JSON, nullable=True)
    meta = Column("metadata", JSON)
    top_p = Column(Float, default=1.0)
    temperature = Column(Float, default=1.0)
    milvus_collection = Column(String(50), nullable=True)
    response_format = Column(String(36), default="auto")
    assistant_type = Column(String(50), nullable=True, default=None)
    # Ceiling on the model's output tokens for THIS assistant. NULL = use the service
    # default. Needed for reasoning models: they spend output tokens on thinking, so a
    # single shared ceiling leaves them no room to write the answer (CRM-5510).
    max_completion_tokens = Column(Integer, nullable=True)
    # Relationships

    parent = relationship("AssistantModel", remote_side=[assistant_id], back_populates="subagents")
    subagents = relationship("AssistantModel", back_populates="parent")

    messages = relationship("MessageModel", back_populates="assistant")
    runs = relationship("RunModel", back_populates="assistant")
    vector_documents = relationship("VectorDocument", back_populates="assistant", cascade="all, delete-orphan")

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
            "metadata": self.meta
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
    assistant_id = Column(String(50), ForeignKey("assistants.assistant_id"), nullable=True)
    run_id = Column(String(50), ForeignKey("runs.run_id"), nullable=True)

    role = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    attachments = Column(Text, nullable=True)
    meta = Column("metadata", JSON)
    tool_resources = Column(Text, nullable=True)
    # Relationships
    thread = relationship("ThreadModel", back_populates="messages")
    assistant = relationship("AssistantModel", back_populates="messages")
    run = relationship("RunModel", back_populates="messages")


class VectorDocument(Base):
    __tablename__ = "vector_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    assistant_id = Column(String(50), ForeignKey("assistants.assistant_id"), nullable=False)

    milvus_collection = Column(String(255))
    source = Column(String(255))
    meta = Column("metadata", JSON)
    status = Column(String(36))
    created_at = Column(DateTime, default=datetime.now)

    assistant = relationship("AssistantModel", back_populates="vector_documents")

    def to_dict(self):
        return {
            "id": self.id,
            "assistant_id": self.assistant_id,
            "milvus_collection": self.milvus_collection,
            "source": self.source,
            "meta": self.meta,
            "status": self.status,
            "created_at": self.created_at
        }

class FlowStageModel(Base):
    __tablename__ = "flow_stages"

    stage_id = Column(String(50), primary_key=True)
    assistant_id = Column(String(50), ForeignKey("assistants.assistant_id"), nullable=False)
    name = Column(String(256), nullable=False)
    prompt = Column(Text, nullable=False)
    tools = Column(JSON, nullable=True)
    is_initial = Column(Boolean, default=False)
    created_at = Column(Integer, nullable=False)

    def to_dict(self):
        return {
            "id": self.stage_id,
            "object": "flow.stage",
            "assistant_id": self.assistant_id,
            "name": self.name,
            "prompt": self.prompt,
            "tools": self.tools or [],
            "is_initial": self.is_initial,
            "created_at": self.created_at,
        }


class FlowTransitionModel(Base):
    __tablename__ = "flow_transitions"

    transition_id = Column(String(50), primary_key=True)
    from_stage_id = Column(String(50), ForeignKey("flow_stages.stage_id"), nullable=False)
    to_stage_id = Column(String(50), ForeignKey("flow_stages.stage_id"), nullable=False)
    condition = Column(Text, nullable=False)
    priority = Column(Integer, default=0)

    def to_dict(self):
        return {
            "id": self.transition_id,
            "object": "flow.transition",
            "from_stage_id": self.from_stage_id,
            "to_stage_id": self.to_stage_id,
            "condition": self.condition,
            "priority": self.priority,
        }


class ThreadFlowStateModel(Base):
    __tablename__ = "thread_flow_state"

    thread_id = Column(String(50), ForeignKey("threads.thread_id"), primary_key=True)
    stage_id = Column(String(50), ForeignKey("flow_stages.stage_id"), nullable=False)
    updated_at = Column(Integer, nullable=False)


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


ModelBase.metadata.create_all(engine)
Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)

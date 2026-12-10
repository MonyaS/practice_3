from __future__ import annotations

import uuid
from datetime import datetime

from apps.assistants.assistant_class import Assistant
from apps.assistants.utils import get_assistant_language
from apps.general.utils import get_list_with_pagination
from apps.general.validation import merge_metadata
from apps.runs.sql_service import get_runs_from_filters, update_run
from apps.threads.thread_class import Thread
from sql_services.models import RunModel

# Internal state kept in runs.metadata; never taken from or erasable by a client.
RESERVED_RUN_KEYS = ("required_action", "additional_instructions")


class Run:
    def __init__(
        self,
        run_id,
        assistant,
        thread,
        additional_instructions="",
        additional_messages=None,
        status="ready",
        model="gpt-4o",
        language=None,
        instructions=None,
        tools=None,
        metadata=None,
        temperature=1.0,
        top_p=1.0,
        max_prompt_tokens=1000,
        max_completion_tokens=1000,
        parallel_tool_calls=True,
        reasoning_effort=None,
        response_format="auto",
        stream=None,
        tool_choice="auto",
        truncation_strategy=None,
        created_at=None,
        incomplete_details=None,
        usage=None,
        last_error=None,
        started_at=None,
        completed_at=None,
        failed_at=None,
    ):
        self.run_id = run_id
        self.chat_history = None
        self.assistant: Assistant | None = assistant
        self.thread: Thread | None = thread
        self.object = "thread.run"
        self.status = status
        self.model = model
        self.instructions = instructions
        self.additional_instructions = additional_instructions
        self.additional_messages = additional_messages
        self.tools = tools or []
        self.metadata = metadata or {}
        self.temperature = temperature
        self.top_p = top_p
        self.max_prompt_tokens = max_prompt_tokens
        self.max_completion_tokens = max_completion_tokens
        self.created_at = created_at
        self.started_at = started_at
        self.expires_at = None
        self.cancelled_at = None
        self.failed_at = failed_at
        self.completed_at = completed_at

        self.last_error = last_error

        # {"reason": "max_steps|budget|timeout|error"} when status == "incomplete"
        self.incomplete_details = incomplete_details
        # {"input_tokens", "output_tokens", "cached_tokens", "total_tokens", "cost_usd", "steps"}
        self.usage = usage
        self.parallel_tool_calls = parallel_tool_calls
        self.reasoning_effort = reasoning_effort
        self.response_format = response_format
        self.stream = stream
        self.tool_choice = tool_choice
        self.truncation_strategy = (
            truncation_strategy
            if truncation_strategy
            else {"type": "auto", "last_messages": None}
        )

        self.language = language

    @staticmethod
    async def runs_list(data: dict) -> dict:
        """
        Get list of Run.
        :param data:
        :return:
        """
        # Create thread obj
        runs, total_count = await get_runs_from_filters(
            thread_id=data["thread_id"],
            after=data.get("after"),
            before=data.get("before"),
            limit=data.get("limit"),
            offset=data.get("offset"),
            order=data.get("order"),
            run_id=data.get("run_id"),
        )

        runs = [Run.from_db_data(run) for run in runs]
        runs_data = [run.__dict__ for run in runs]
        return get_list_with_pagination(
            runs_data, data.get("limit"), data.get("offset"), total_count
        )

    @classmethod
    async def get_run_from_id(cls, thread_id, run_id):
        """
        Get Message obj from db
        :param thread_id:
        :param run_id:
        :return:
        """
        run = await get_runs_from_filters(thread_id=thread_id, run_id=run_id)
        if not run:
            return None
        run_obj = cls.from_db_data(run)
        return run_obj

    @classmethod
    def from_db_data(cls, run_data: RunModel):
        return cls(
            run_id=run_data.run_id,
            thread=run_data.thread,
            assistant=run_data.assistant,
            model=run_data.model,
            instructions=run_data.instructions,
            language=run_data.language,
            max_completion_tokens=run_data.max_completion_tokens,
            max_prompt_tokens=run_data.max_prompt_tokens,
            metadata=run_data.meta,
            parallel_tool_calls=run_data.parallel_tool_calls,
            reasoning_effort=run_data.reasoning_effort,
            response_format=run_data.response_format,
            stream=run_data.stream,
            temperature=run_data.temperature,
            tool_choice=run_data.tool_choice,
            tools=run_data.tools,
            top_p=run_data.top_p,
            truncation_strategy=run_data.truncation_strategy,
            created_at=run_data.created_at,
            status=run_data.status,
            incomplete_details=run_data.incomplete_details,
            usage=run_data.usage,
            last_error=run_data.last_error,
            started_at=run_data.started_at,
            completed_at=run_data.completed_at,
            failed_at=run_data.failed_at,
            additional_instructions=(run_data.meta or {}).get(
                "additional_instructions", ""
            ),
        )

    @classmethod
    async def get_run_for_execution(cls, thread_id, run_id):
        """Run with real Thread (messages loaded) and Assistant domain objects, for resuming after confirm."""
        run = await cls.get_run_from_id(thread_id, run_id)
        if not run:
            return None
        run.thread = await Thread.get_thread_from_id(thread_id)
        run.assistant = await Assistant.get_assistant_from_id(
            run.assistant.assistant_id
        )
        return run

    @classmethod
    async def modify_run(cls, thread_id, run_id, data: dict):
        """Apply a client update (metadata only); None when the run does not exist."""
        stored = await get_runs_from_filters(thread_id=thread_id, run_id=run_id)
        if not stored:
            return None
        if "metadata" in data:
            data["metadata"] = merge_metadata(
                data["metadata"], stored.meta, RESERVED_RUN_KEYS
            )
        await update_run(thread_id, run_id, data)
        return await cls.get_run_from_id(thread_id, run_id)

    @classmethod
    async def add_run(cls, data):
        created_at = datetime.now().timestamp()  # noqa: DTZ005

        thread = await Thread.get_thread_from_id(data["thread_id"])
        assistant = await Assistant.get_assistant_from_id(data["assistant_id"])
        # additional_instructions has no column of its own; keep it in metadata so confirm can rebuild the prompt
        metadata = merge_metadata(data.get("metadata"), None, RESERVED_RUN_KEYS)
        if data.get("additional_instructions"):
            metadata["additional_instructions"] = data["additional_instructions"]
        run_obj = cls(
            run_id=f"run_{uuid.uuid4()!s}",
            thread=thread,
            assistant=assistant,
            model=data.get("model", assistant.model),
            instructions=data.get("instructions", ""),
            language=data.get("language", get_assistant_language(assistant).language)
            or get_assistant_language(assistant).language,
            additional_instructions=data.get("additional_instructions", ""),
            additional_messages=data.get("additional_messages", []),
            max_completion_tokens=data.get("max_completion_tokens"),
            max_prompt_tokens=data.get("max_prompt_tokens"),
            metadata=metadata,
            parallel_tool_calls=data.get("parallel_tool_calls"),
            reasoning_effort=data.get("reasoning_effort"),
            response_format=data.get("response_format", assistant.response_format),
            stream=data.get("stream", False),
            temperature=data.get("temperature", assistant.temperature),
            tool_choice=data.get("tool_choice"),
            tools=data.get("tools", assistant.tools),
            top_p=data.get("top_p", assistant.top_p),
            truncation_strategy=data.get("truncation_strategy"),
            created_at=created_at,
        )
        return run_obj

    @property
    def __dict__(self):
        return {
            "id": self.run_id,
            "object": "thread.run",
            "created_at": self.created_at,
            "assistant_id": self.assistant.assistant_id,
            "thread_id": self.thread.thread_id,
            "status": self.status,
            "started_at": self.started_at,
            "expires_at": self.expires_at,
            "cancelled_at": self.cancelled_at,
            "failed_at": self.failed_at,
            "completed_at": self.completed_at,
            "last_error": self.last_error,
            "model": self.model,
            "instructions": self.instructions,
            "language": self.language,
            "incomplete_details": self.incomplete_details,
            "tools": self.tools,
            "metadata": self.metadata,
            "usage": self.usage,
            "required_action": (self.metadata or {}).get("required_action"),
            "temperature": self.temperature,
            "top_p": self.top_p,
            "max_prompt_tokens": self.max_prompt_tokens,
            "max_completion_tokens": self.max_completion_tokens,
            "truncation_strategy": self.truncation_strategy,
            "response_format": self.response_format,
            "tool_choice": self.tool_choice,
            "parallel_tool_calls": self.parallel_tool_calls,
        }

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.prompts import PromptTemplate
from langchain_core.tools import BaseTool, StructuredTool

from apps.ai_agent.agent_loop import AgentLoop, LoopResult, StopReason
from apps.ai_agent.chat_model import build_chat_model
from apps.ai_agent.memory import compress_history, summary_message
from apps.ai_agent.message_codec import (
    SUMMARY_TYPE,
    close_dangling_calls,
    message_to_row,
    row_type,
    rows_to_messages,
)
from apps.ai_agent.system_prompt import load_system_prompt
from apps.ai_agent.tool_layer import ToolLayer
from apps.ai_agent.tools.utils import get_tools_for_assistant
from apps.ai_agent.trace import Tracer
from apps.assistants.assistant_class import Assistant
from apps.memory.fact_class import Fact
from apps.messages.message_class import Message
from apps.messages.sql_service import add_message
from apps.prompts.prompt_class import Prompt
from apps.prompts.sql_service import get_prompt_variables
from apps.runs.run_class import Run
from apps.runs.sql_service import add_run, update_run

log = logging.getLogger(__name__)

# Ceiling on the model's output tokens when neither the run nor the assistant card asks
# for a specific one.
DEFAULT_MAX_COMPLETION_TOKENS = 8192

USAGE_SUM_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "total_tokens",
    "cost_usd",
    "steps",
)


class LLMAgent:
    def __init__(self, run: Run):
        self.assistant: Assistant = run.assistant
        self.thread = run.thread
        self.run = run
        self.user_id: str | None = (self.thread.metadata or {}).get("user_id")
        self.last_created_at = 0.0

    def invoke(self):
        """New run: persist it, build the context, run the agent loop."""
        self.run.started_at = datetime.now().timestamp()  # noqa: DTZ005
        self.run.status = "in_progress"
        add_run(self.run)
        return self.execute(approvals=None)

    def resume(self, approve: bool):
        """Continue a run paused with `requires_action`: the user's answer decides the pending tool call.

        The caller has already claimed the run (claim_run_for_resume), so the DB status is in_progress.
        """
        required = (self.run.metadata or {}).get("required_action") or {}
        self.run.status = "in_progress"
        return self.execute(approvals={required.get("tool_call_id"): approve})

    def execute(self, approvals: dict[str | None, bool] | None):
        try:
            model = self.build_model()
            context = self.build_context(model)
            tracer = Tracer(self.run.run_id)
            tools = self.build_tools(tracer)
            loop = AgentLoop(
                model.bind_tools(tools) if tools else model,
                ToolLayer(tools, self.thread.thread_id, tracer),
                tracer,
                model_name=self.assistant.model,
            )
            system = self.build_system_message()
            result = loop.run([system, *context], approvals=approvals)
        except Exception as ex:  # noqa: BLE001
            return self.fail(ex)
        return self.finish(result)

    def build_model(self):
        return build_chat_model(
            self.assistant.provider,
            self.assistant.model,
            temperature=self.assistant.temperature
            if self.run.temperature is None
            else self.run.temperature,
            top_p=self.run.top_p or None,
            max_tokens=self.resolve_max_completion_tokens(
                self.run.max_completion_tokens
            ),
        )

    def build_tools(self, tracer: Tracer) -> list[BaseTool]:
        try:
            tools = list(get_tools_for_assistant(self.assistant))
        except Exception as ex:
            # MCP is down: degrade, the run goes on without MCP tools (memory tool still works)
            log.exception(
                "MCP tools unavailable for run %s; continuing without them",
                self.run.run_id,
            )
            tracer.event("mcp_unavailable", error=str(ex))
            tools = []
        if self.user_id:
            tools.append(self.remember_fact_tool(self.user_id))
        return tools

    @staticmethod
    def remember_fact_tool(user_id: str) -> StructuredTool:
        def remember_fact(key: str, fact: str) -> str:
            Fact.remember(user_id, key[:100], fact, source="user")
            return "Saved."

        return StructuredTool.from_function(
            remember_fact,
            name="remember_fact",
            description="Remember a durable fact or preference the user stated about themselves. "
            "`key` is a short stable id (same key replaces the old fact), `fact` is one short sentence (max 500 characters).",
            metadata={"side_effect": False},
        )

    def build_context(self, model) -> list[BaseMessage]:
        """History as the model sees it: [summary] + last messages; old rows are never deleted."""
        rows = [r for r in self.thread.messages if row_type(r) != SUMMARY_TYPE]
        summaries = [r for r in self.thread.messages if row_type(r) == SUMMARY_TYPE]
        prefix: list[BaseMessage] = []
        if summaries:
            latest = summaries[-1]
            ids = [r.message_id for r in rows]
            kept_from = (latest.metadata or {}).get("kept_from")
            if kept_from in ids:
                rows = rows[ids.index(kept_from) :]
            prefix = [summary_message(latest.content)]

        for data in self.run.additional_messages or []:
            data["thread_id"] = self.thread.thread_id
            rows.append(Message.create_message(data))

        history = close_dangling_calls(rows_to_messages(rows))
        summary, kept = None, 0
        # ponytail: skip compression when synthetic tool answers were injected (history no longer maps 1:1 to rows)
        if len(history) == len(rows):
            try:
                summary, kept = compress_history(prefix + history, model)
            except Exception:
                log.exception("History summarization failed; sending the full history")
        if summary and 0 < kept < len(history):
            first_kept = rows[len(rows) - kept]
            self.add_row(
                "system",
                summary,
                {"type": SUMMARY_TYPE, "kept_from": first_kept.message_id},
            )
            return [summary_message(summary), *history[-kept:]]
        return prefix + history

    def build_system_message(self):
        parts = [load_system_prompt()["text"]]
        prompt = self.get_system_prompt(self.assistant, self.run.language)
        if prompt:
            parts.append(self.format_prompt(prompt.text))
        if self.user_id:
            facts = Fact.facts_block(self.user_id)
            if facts:
                parts.append(facts)
        if self.run.additional_instructions:
            parts.append(self.run.additional_instructions)
        return SystemMessage(content="\n\n".join(parts))

    def format_prompt(self, text: str) -> str:
        variables = {
            "current_date": datetime.now(ZoneInfo("Europe/Kyiv")).strftime("%d/%m/%Y")
        }
        # Global defaults from DB; thread prompt_data below overrides them
        variables.update(get_prompt_variables())
        prompt_data = (self.thread.metadata or {}).get("prompt_data")
        if prompt_data and isinstance(prompt_data, dict):
            variables.update(prompt_data)
        return PromptTemplate.from_template(text).format(**variables)

    def finish(self, result: LoopResult):
        stored = result.new_messages
        if result.run_status == "fail":
            stored = stored[
                :-1
            ]  # the model-error notice is for the trace/last_error, not for the dialog
        for message in stored:
            role, content, metadata = message_to_row(message)
            self.add_row(role, content, metadata)

        now = datetime.now().timestamp()  # noqa: DTZ005
        metadata = {
            k: v for k, v in (self.run.metadata or {}).items() if k != "required_action"
        }
        update: dict = {
            "status": result.run_status,
            "usage": self.merge_usage(self.run.usage, result.usage),
        }
        if result.stop_reason == StopReason.REQUIRES_ACTION:
            metadata["required_action"] = result.required_action
        elif result.run_status == "completed":
            update["completed_at"] = now
        elif result.run_status == "fail":
            update["failed_at"] = now
            update["last_error"] = result.error
        else:
            update["incomplete_details"] = {"reason": result.stop_reason.value}
            update["completed_at"] = now
        update["metadata"] = metadata
        update_run(self.thread.thread_id, self.run.run_id, dict(update))

        self.run.metadata = metadata
        self.run.status = update["status"]
        self.run.usage = update["usage"]
        self.run.completed_at = update.get("completed_at", self.run.completed_at)
        self.run.failed_at = update.get("failed_at", self.run.failed_at)
        self.run.last_error = update.get("last_error", self.run.last_error)
        self.run.incomplete_details = update.get(
            "incomplete_details", self.run.incomplete_details
        )
        return self.run.__dict__, 500 if result.run_status == "fail" else 200

    def fail(self, ex: Exception):
        """Failure before/outside the loop (prompt variables, provider config, MCP down...)."""
        match = re.search(r"missing variables\s+\{([^}]+)\}", str(ex))
        if match:
            variables = re.findall(r"'([^']+)'", match.group(1))
            last_error = f'Missed needed variables: {variables}. Pass it throw thread metadata with "prompt_data".'
        else:
            log.exception("Run %s failed", self.run.run_id)
            last_error = str(ex)
        self.run.failed_at = datetime.now().timestamp()  # noqa: DTZ005
        self.run.status = "fail"
        self.run.last_error = last_error
        update_run(
            self.thread.thread_id,
            self.run.run_id,
            {
                "failed_at": self.run.failed_at,
                "status": self.run.status,
                "last_error": last_error,
            },
        )
        return self.run.__dict__, 500

    @staticmethod
    def merge_usage(previous: dict | None, current: dict) -> dict:
        """A resumed run keeps counting from where the paused part stopped."""
        merged = dict(current)
        for name in USAGE_SUM_FIELDS:
            merged[name] = (previous or {}).get(name, 0) + current.get(name, 0)
        return merged

    def add_row(self, role: str, content: str, metadata: dict | None = None) -> None:
        # Monotonic created_at: rows of one run are written in one burst and must keep their order.
        now = datetime.now().timestamp()  # noqa: DTZ005
        self.last_created_at = max(now, self.last_created_at + 0.000001)
        add_message(
            Message(
                message_id=f"msg_{uuid.uuid4()}",
                thread_id=self.thread.thread_id,
                assistant_id=self.assistant.assistant_id,
                run_id=self.run.run_id,
                role=role,
                content=content,
                metadata=metadata,
                created_at=self.last_created_at,
            )
        )

    def get_system_prompt(self, assistant_obj, language) -> Prompt | None:
        return self.select_prompt(assistant_obj, language)

    def select_prompt(self, assistant_obj, language) -> Prompt | None:
        # If only one prompt inside
        if len(assistant_obj.prompts) == 1:
            return Prompt.from_db_data(assistant_obj.prompts[0])

        # Get prompts from assistant
        prompts = {}
        for obj in assistant_obj.prompts:
            obj = Prompt.from_db_data(obj)
            prompts[obj.language] = obj

        if not language:
            log.warning(
                "Assistant %s has no language %s", assistant_obj.assistant_id, language
            )
            return prompts.get(self.run.language)
        elif prompts.get(language):
            return prompts.get(language)
        else:
            log.warning(
                "Assistant %s has no language %s", assistant_obj.assistant_id, language
            )
            return prompts.get(self.run.language)

    def resolve_max_completion_tokens(self, max_completion_tokens) -> int:
        """Output-token ceiling: the run asked for it -> the assistant card -> the default.

        Reasoning models spend output tokens on thinking, so one assistant can be given more room
        via its card without touching the others (CRM-5510). The card value is validated at the
        API boundary (assistants/docs.py, validate.Range).
        """
        return (
            max_completion_tokens
            or self.assistant.max_completion_tokens
            or DEFAULT_MAX_COMPLETION_TOKENS
        )

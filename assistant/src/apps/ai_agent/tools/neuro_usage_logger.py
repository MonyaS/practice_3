from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any

from itstep_logger import get_logger
from itstep_neuro_client import LogRequest, NeuroService
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.outputs import LLMResult

from config import NEURO_HOST, NEURO_TOKEN

log = get_logger()

# Agent context can be tens of kilobytes (transcripts, attachments); neuro does not
# truncate on its own, so cap prompt/response length before shipping. Constant on
# purpose — this is not a tunable business setting.
MAX_TEXT_LENGTH = 8000
_TRUNCATION_MARKER = "... [truncated]"

# Cap on prompts held between on_*_start and on_llm_end. One user request is a
# handful of LLM calls (tool loop + subagents), so this is far above normal use
# and only guards against entries whose end-callback never fires.
MAX_PENDING_PROMPTS = 64


def _truncate(text: str) -> str:
    if len(text) <= MAX_TEXT_LENGTH:
        return text
    return text[:MAX_TEXT_LENGTH] + _TRUNCATION_MARKER


def _messages_to_text(messages: list[list[BaseMessage]]) -> str:
    parts: list[str] = []
    for batch in messages:
        for message in batch:
            content = getattr(message, "content", "")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        text = block.get("text")
                        if text:
                            parts.append(str(text))
                    else:
                        parts.append(str(block))
            elif content:
                parts.append(str(content))
    return "\n".join(parts)


def _generations_to_text(response: LLMResult) -> str:
    parts: list[str] = []
    for batch in response.generations:
        for generation in batch:
            message = getattr(generation, "message", None)
            content = getattr(message, "content", None)
            if content is None:
                content = getattr(generation, "text", "")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        text = block.get("text")
                        if text:
                            parts.append(str(text))
                    else:
                        parts.append(str(block))
            elif content:
                parts.append(str(content))
    return "\n".join(parts)


class NeuroUsageLogger(BaseCallbackHandler):
    """Post-hoc usage logging of direct Gemini calls into neuro.

    Gemini goes straight to Google (bypassing the neuro gateway), so its usage is
    never recorded by neuro itself. This callback ships one usage record per LLM
    call (``on_llm_end`` / ``on_llm_error``) so ai-dashboard sees the cost.

    Only wired into the gemini branch of ``build_chat_model()`` — the
    ``NeuroChatModel`` branch is logged by neuro on its own, duplicating it here
    would double-count. Sending is fire-and-forget in a daemon thread and never
    raises: ``NeuroService.add_logs`` is a synchronous ``requests.post`` with a
    30s timeout that raises ``ValueError`` on any error, which must not block or
    break the user response.
    """

    def __init__(self, service: str, model: str, project_id: int, config: dict[str, Any]) -> None:
        self.service = service
        self.model = model
        self.project_id = project_id
        self.config = config
        # Prompts are only available in on_chat_model_start; keyed by run_id so
        # parallel tool-loop / subagent calls do not mix up their prompts.
        # Bounded: a run whose on_llm_end/on_llm_error never fires (cancelled or
        # an exception before the callback) would otherwise leave its entry here
        # forever, so the oldest entries are evicted once the cap is reached.
        self._prompts: OrderedDict[str, str] = OrderedDict()

    def _remember_prompt(self, run_id: str, text: str) -> None:
        """Store a prompt under run_id, dropping the oldest entries past the cap.

        An empty run_id is not stored: every run would collide on the same key,
        mixing up prompts of parallel calls, and on_llm_end could never pop it
        reliably. The record is simply logged without its prompt in that case.
        """
        if not run_id:
            log.warning("NeuroUsageLogger got an empty run_id; logging without the prompt")
            return
        self._prompts[run_id] = text
        while len(self._prompts) > MAX_PENDING_PROMPTS:
            self._prompts.popitem(last=False)

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        **kwargs: Any,
    ) -> None:
        try:
            self._remember_prompt(str(kwargs.get("run_id", "")), _messages_to_text(messages))
        except Exception as exception:
            log.error(f"NeuroUsageLogger failed to capture prompt: {exception}")

    def on_llm_start(
        self,
        serialized: dict[str, Any],
        prompts: list[str],
        **kwargs: Any,
    ) -> None:
        try:
            self._remember_prompt(
                str(kwargs.get("run_id", "")),
                "\n".join(str(p) for p in prompts),
            )
        except Exception as exception:
            log.error(f"NeuroUsageLogger failed to capture prompt: {exception}")

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        # The whole body is guarded: this callback runs inside langchain's
        # callback manager, and anything raised here surfaces as an error on the
        # user's request path (and lands in Sentry). Usage accounting must never
        # do that — worst case we silently lose one record.
        try:
            run_id = str(kwargs.get("run_id", ""))
            prompt = self._prompts.pop(run_id, "")
            try:
                generation = response.generations[0][0]
                usage = getattr(generation.message, "usage_metadata", {}) or {}
            except (IndexError, AttributeError):
                usage = {}

            input_tokens = usage.get("input_tokens", 0) or 0
            output_tokens = usage.get("output_tokens", 0) or 0
            total_tokens = usage.get("total_tokens", 0) or (input_tokens + output_tokens)

            request = LogRequest(
                service=self.service,
                model=self.model,
                prompt=_truncate(prompt),
                response=_truncate(_generations_to_text(response)),
                status="success",
                project_id=self.project_id,
                tokens=total_tokens or None,
                input_tokens=input_tokens or None,
                output_tokens=output_tokens or None,
                # neuro's use_cache means "neuro gateway cache"; a direct Google call
                # never touches it. Google prompt-caching (input_token_details.cache_read)
                # already travels inside usage= and stays there.
                use_cache=False,
                config=self.config,
                usage=dict(usage),
            )
            self._dispatch(request)
        except Exception as exception:
            log.error(f"NeuroUsageLogger failed to log a successful call: {exception}")

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        # Guarded for the same reason as on_llm_end — see the comment there.
        try:
            run_id = str(kwargs.get("run_id", ""))
            prompt = self._prompts.pop(run_id, "")
            request = LogRequest(
                service=self.service,
                model=self.model,
                prompt=_truncate(prompt),
                response=_truncate(str(error)),
                status="fail",
                project_id=self.project_id,
                config=self.config,
            )
            self._dispatch(request)
        except Exception as exception:
            log.error(f"NeuroUsageLogger failed to log a failed call: {exception}")

    def _dispatch(self, request: LogRequest) -> None:
        threading.Thread(target=self._send, args=(request,), daemon=True).start()

    def _send(self, request: LogRequest) -> None:
        try:
            NeuroService(api_host=NEURO_HOST.get(), api_key=NEURO_TOKEN.get()).add_logs(request)
        except Exception as exception:
            log.error(f"NeuroUsageLogger failed to send usage to neuro: {exception}")

from __future__ import annotations

import logging

from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.messages import BaseMessage, HumanMessage, RemoveMessage

import config

log = logging.getLogger(__name__)

SUMMARY_PREFIX = "Here is a summary of the conversation to date:\n\n"


def compress_history(
    messages: list[BaseMessage],
    model,
    trigger_tokens: int | None = None,
    keep_messages: int | None = None,
) -> tuple[str | None, int]:
    """Summarize the old part of `messages` once they exceed the token threshold.

    Returns (summary_text, kept) where `kept` is how many trailing messages stay verbatim, or (None, 0)
    when nothing had to be compressed. Pure function: it persists nothing.
    ponytail: relies on SummarizationMiddleware.before_model(state, None) - langchain internals (checked on 1.5.2).
    """
    middleware = SummarizationMiddleware(
        model,
        trigger=("tokens", trigger_tokens or config.SUMMARY_TRIGGER_TOKENS),
        keep=("messages", keep_messages or config.SUMMARY_KEEP_MESSAGES),
    )
    update = middleware.before_model({"messages": list(messages)}, None)  # type: ignore[arg-type]
    if not update:
        return None, 0
    rest = [m for m in update["messages"] if not isinstance(m, RemoveMessage)]
    if not rest or not isinstance(rest[0], HumanMessage):
        return None, 0
    summary = str(rest[0].content).removeprefix(SUMMARY_PREFIX)
    return summary, len(rest) - 1


def summary_message(summary: str) -> HumanMessage:
    return HumanMessage(content=SUMMARY_PREFIX + summary)

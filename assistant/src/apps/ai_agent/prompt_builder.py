"""Pure helpers for the assistant prompt (no DB, no network) — unit-testable on their own.

Why this module exists: since 2025-09-04 the last user message reached the model TWICE —
whole, inside ``chat_history`` (the full thread went into the memory), and again as
text through ``("user", "{input}")``. On chat messages that cost a few dozen tokens
and nobody noticed; on a 20k-token video transcript it doubled the price of the call.
"""
from __future__ import annotations

from langchain_core.messages import BaseMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder


def split_last_user_message(messages: list[BaseMessage]) -> tuple[list[BaseMessage], BaseMessage | None]:
    """History for ``chat_history`` and the message for ``input`` — disjoint.

    The last message is taken out of the history only when it is the user's turn;
    otherwise (thread ends with a tool/assistant message) the history stays whole and
    ``input`` is empty.
    """
    if messages and messages[-1].type == "human":
        return messages[:-1], messages[-1]

    return list(messages), None


def build_assistant_prompt(system_prompt: str, additional_instructions: str = "") -> ChatPromptTemplate:
    """Prompt template of the plain (no subagents) assistant.

    ``input`` is a ``MessagesPlaceholder``, not a ``"{input}"`` string: the last user
    message goes in as a ready ``HumanMessage``, so its attachments survive — content
    blocks for gemini, ``additional_kwargs["attachments"]`` links for neuro — and it
    appears in the request exactly once, because the history no longer contains it.
    """
    messages: list = [("system", system_prompt)]
    if additional_instructions:
        safe_additional_instructions = additional_instructions.replace("{", "{{").replace("}", "}}")
        messages.append(("system", safe_additional_instructions))

    messages.extend([
        MessagesPlaceholder(variable_name="chat_history"),
        MessagesPlaceholder(variable_name="input"),
        ("placeholder", "{agent_scratchpad}"),
    ])

    return ChatPromptTemplate.from_messages(messages)

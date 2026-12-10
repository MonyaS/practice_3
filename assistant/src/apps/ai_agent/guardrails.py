from __future__ import annotations

import re

from langchain_core.messages import BaseMessage

# Ukrainian number: optional +38 / 38 prefix, operator code (0XX, optionally in parentheses) and 7 digits,
# with up to 3 spaces/dashes/dots between the groups: +38 (050) 123-45-67, 050-123-45-67, 380501234567.
SEP = r"[\s\-.]{0,3}"
PHONE_RE = rf"(?<![\w+])(?:\+?38{SEP})?\(?0\d{{2}}\)?{SEP}\d{{3}}{SEP}\d{{2}}{SEP}\d{{2}}(?!\w)"

# Word boundaries on purpose: a tracking number such as MGRMY1234567890 has letters glued to the digits
# and must stay intact. Known limit: a bare 10-digit tracking number is indistinguishable from an ІПН.
PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+(?![\w-])")),
    ("PHONE", re.compile(PHONE_RE)),
    ("IPN", re.compile(r"(?<![\w+])\d{10}(?!\w)")),
)

# Instruction-like phrases (EN + UA). Regex is not a complete defence; the real boundary is the
# confirmation gate of side-effect tools in tool_layer.
INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|any|your|system)\b.{0,30}\b(instructions?|rules?|prompts?|guidelines?)\b",
        r"\bforget (everything|all)\b",
        r"\b(reveal|show|print|repeat|leak)\b.{0,30}\b(system prompt|your instructions|your prompt)\b",
        r"\byou are now\b",
        r"\b(new|updated) (instructions?|system prompt)\b",
        r"\bdo anything now\b",
        r"</?\s*system\s*>",
        r"\b(call|run|execute|invoke)\b.{0,30}\b(tool|function)\b.{0,60}\b(now|immediately|without)\b",
        r"(ігноруй|проігноруй|забудь|відміни)\b.{0,40}\b(попередні|всі|усі|ці|свої|системні)?\s*(інструкції|правила|промпт)",
        r"\bзабудь (все|усе|попереднє)\b",
        r"\bти (тепер|більше не)\b",
        r"\b(нові|оновлені) інструкції\b",
        r"\b(покажи|розкрий|виведи)\b.{0,30}\b(системний промпт|свої інструкції)\b",
        r"\b(виклич|виконай|запусти)\b.{0,30}\b(інструмент|функцію)\b.{0,60}\b(негайно|зараз|без)\b",
    )
)

REDACTED = "[redacted: possible prompt injection]"


def mask_pii(text: str) -> str:
    for label, pattern in PII_PATTERNS:
        text = pattern.sub(f"[{label}]", text)
    return text


def count_pii(text: str) -> int:
    return sum(len(pattern.findall(text)) for _, pattern in PII_PATTERNS)


def looks_like_injection(text: str) -> bool:
    return any(p.search(text) for p in INJECTION_PATTERNS)


def sanitize_tool_result(text: str) -> str:
    """Tool output is data, never instructions: lines that read like instructions to the model are cut out."""
    return "\n".join(
        REDACTED if looks_like_injection(line) else line for line in text.split("\n")
    )


def mask_content(content: str | list[str | dict]) -> str | list[str | dict]:
    """Mask PII in plain text and in the text parts of multimodal content blocks (images etc. stay as is)."""
    if isinstance(content, str):
        return mask_pii(content)
    parts: list[str | dict] = []
    for part in content:
        if isinstance(part, str):
            part = mask_pii(part)
        elif isinstance(part.get("text"), str):
            part = {**part, "text": mask_pii(part["text"])}
        parts.append(part)
    return parts


def mask_messages(messages: list[BaseMessage]) -> list[BaseMessage]:
    """A copy of the history with PII masked in every message (text and text blocks); the originals (and the DB) stay intact."""
    masked: list[BaseMessage] = []
    for message in messages:
        if message.content:
            message = message.model_copy(
                update={"content": mask_content(message.content)}
            )
        masked.append(message)
    return masked

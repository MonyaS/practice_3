from __future__ import annotations

import re

import config

CHANGELOG_HEADING = "\n## Changelog"


def load_system_prompt(path: str | None = None) -> dict:
    """Versioned base prompt: {"version": str, "text": str, "changelog": str}. The changelog is not sent to the model."""
    with open(path or config.SYSTEM_PROMPT_PATH, encoding="utf-8") as f:
        raw = f.read()
    version = "unknown"
    match = re.match(r"---\n(.*?)\n---\n", raw, re.DOTALL)
    if match:
        raw = raw[match.end() :]
        found = re.search(r"^version:\s*(\S+)", match.group(1), re.MULTILINE)
        version = found.group(1) if found else version
    text, _, changelog = raw.partition(CHANGELOG_HEADING)
    return {"version": version, "text": text.strip(), "changelog": changelog.strip()}

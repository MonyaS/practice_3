#!/usr/bin/env python3
"""Entry point: `docker compose up` for rag+mcp+assistant, then a CLI chat against the assistant.

Stdlib-only on purpose (urllib, not requests): nothing to install on the host besides Docker — the
".venv blank, .env filled" criterion in `tasks/00-overall-plan.md`. The CLI itself
(`assistant/src/cli.py`, needs `requests`) runs *inside* the already-built assistant container via
`docker compose exec`, so the host never needs a Python venv at all.

Usage: `python main.py [--assistant asst_...] [--user-id me]`
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSISTANT_URL = f"http://127.0.0.1:{os.getenv('ASSISTANT_PORT', '3009')}"
TOKEN = os.getenv("AUTHORIZATION_TOKEN", "local-dev-token")


def compose_up() -> None:
    print("docker compose up -d --build ...")
    subprocess.run(["docker", "compose", "up", "-d", "--build"], cwd=ROOT, check=True)


def wait_healthy(timeout_s: float = 180) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{ASSISTANT_URL}/health", timeout=2) as r:
                if r.status == 200:
                    print("assistant is up.")
                    return
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2)
    raise TimeoutError(f"assistant did not become healthy at {ASSISTANT_URL} in {timeout_s}s")


def api(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        ASSISTANT_URL + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as r:
        return json.loads(r.read())


DEFAULT_TOOLS = [
    "calculate_chargeable_weight",
    "get_order_information",
    "get_user_balance",
    "get_packages_list",
    "get_all_buyout_websites",
    "search_in_knowledge_base",
]


def ensure_assistant() -> str:
    created = api(
        "POST",
        "/assistants",
        {
            "provider": "openai",
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "name": "default",
            "prompts": [{"language": "uk", "text": "Ти — корисний асистент. Сьогодні {current_date}."}],
            "tools": DEFAULT_TOOLS,
        },
    )
    return created["id"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assistant", help="existing assistant id; creates a default one if omitted")
    parser.add_argument("--user-id")
    args = parser.parse_args()

    compose_up()
    wait_healthy()
    assistant_id = args.assistant or ensure_assistant()
    print(f"assistant_id = {assistant_id}")

    cli_args = [
        "docker",
        "compose",
        "exec",
        "-it",
        "assistant",
        "python",
        "src/cli.py",
        "--assistant",
        assistant_id,
    ]
    if args.user_id:
        cli_args += ["--user-id", args.user_id]
    os.chdir(ROOT)
    os.execvp(cli_args[0], cli_args)


if __name__ == "__main__":
    main()

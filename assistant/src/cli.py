"""Thin terminal client for the assistant API: chat, /good, /bad <text>, y/n confirmation of side effects.

    python src/cli.py --assistant asst_... [--user-id me] [--url http://127.0.0.1:3009]
Token comes from AUTHORIZATION_TOKEN.
"""

from __future__ import annotations

import argparse
import os

import requests


def call(args: argparse.Namespace, method: str, path: str, **kwargs) -> dict:
    response = requests.request(
        method,
        args.url + path,
        headers={"Authorization": f"Bearer {args.token}"},
        timeout=180,
        **kwargs,
    )
    if response.status_code >= 400 and response.status_code != 500:
        raise SystemExit(f"{method} {path} -> {response.status_code}: {response.text}")
    return response.json()


def last_answer(args: argparse.Namespace, thread_id: str) -> dict:
    rows = call(
        args,
        "GET",
        f"/threads/{thread_id}/messages",
        params={"order": "desc", "limit": 1},
    )["data"]
    return rows[0]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--assistant", required=True)
    parser.add_argument("--user-id")
    parser.add_argument("--url", default="http://127.0.0.1:3009")
    parser.add_argument("--token", default=os.getenv("AUTHORIZATION_TOKEN", ""))
    args = parser.parse_args()

    body: dict[str, list[str] | dict[str, str]] = {"messages": []}
    if args.user_id:
        body["metadata"] = {"user_id": args.user_id}
    thread_id = call(args, "POST", "/threads", json=body)["id"]
    answer: dict = {}

    while True:
        text = input("you> ").strip()
        if not text:
            continue
        if text in ("/quit", "/exit"):
            return
        if text.startswith(("/good", "/bad")):
            if not answer:
                print("nothing to rate yet")
                continue
            rating, _, correction = text[1:].partition(" ")
            payload = {
                "rating": rating,
                **({"correction": correction.strip()} if correction.strip() else {}),
            }
            print(
                call(args, "POST", f"/messages/{answer['id']}/feedback", json=payload)
            )
            continue

        call(
            args,
            "POST",
            f"/threads/{thread_id}/messages",
            json={"role": "user", "content": text},
        )
        run = call(
            args,
            "POST",
            f"/threads/{thread_id}/runs",
            json={"assistant_id": args.assistant},
        )
        while run.get("status") == "requires_action":
            required = run["required_action"]
            print(f"confirm> {required['tool']}({required['args']}) [y/n]")
            approve = input("confirm> ").strip().lower() == "y"
            run = call(
                args,
                "POST",
                f"/threads/{thread_id}/runs/{run['id']}/confirm",
                json={"approve": approve},
            )
        if run.get("status") == "fail":
            print(f"error: {run.get('last_error')}")
            continue
        answer = last_answer(args, thread_id)
        print(f"bot> {answer['content']}")


if __name__ == "__main__":
    main()

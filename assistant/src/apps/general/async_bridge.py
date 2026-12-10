from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import TypeVar

T = TypeVar("T")


def call_async(
    coro: Coroutine[object, object, T], loop: asyncio.AbstractEventLoop | None
) -> T:
    """Run an async DB call from sync code that lives in a worker thread (the agent loop and its tools).

    With the app's running `loop` the coroutine is scheduled there, so the async engine keeps using
    its own event loop and connections. Without a loop (plain scripts, sync tests) a private one is used.
    Must never be called from the event loop thread itself: it would block the loop it waits for.
    """
    if loop is not None and loop.is_running():
        return asyncio.run_coroutine_threadsafe(coro, loop).result()
    return asyncio.run(coro)

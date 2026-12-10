from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import TimeoutError as FutureTimeout
from typing import TYPE_CHECKING

from langchain_core.tools import StructuredTool

if TYPE_CHECKING:
    from langchain_mcp_adapters.client import MultiServerMCPClient

import config

log = logging.getLogger(__name__)


class McpClient:
    """One MultiServerMCPClient per process, driven from a background event-loop thread.

    The agent runs in a sync worker thread, so every call is a `run_coroutine_threadsafe(...).result(timeout)`:
    a hung MCP server blocks a worker for at most `timeout`, never forever.
    The tool list is cached after the first successful load.
    """

    def __init__(self, url: str | None = None, timeout: float | None = None) -> None:
        self.url = url or config.MCP_URL
        self.timeout = timeout or config.MCP_TIMEOUT_S
        self.loop: asyncio.AbstractEventLoop | None = None
        self.client: MultiServerMCPClient | None = None
        self.tools: list[StructuredTool] | None = None
        self.lock = threading.Lock()

    def ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self.lock:
            if self.loop is None:
                self.loop = asyncio.new_event_loop()
                threading.Thread(
                    target=self.loop.run_forever, name="mcp-loop", daemon=True
                ).start()
            return self.loop

    def run_sync(self, coro, timeout: float | None = None):
        future = asyncio.run_coroutine_threadsafe(coro, self.ensure_loop())
        try:
            return future.result(timeout or self.timeout)
        except FutureTimeout:
            future.cancel()
            raise TimeoutError(f"MCP call exceeded {timeout or self.timeout}s")

    def get_tools(self) -> list[StructuredTool]:
        if self.tools is not None:
            return self.tools
        from langchain_mcp_adapters.client import (
            MultiServerMCPClient,
        )  # heavy import, only when MCP is used

        client = MultiServerMCPClient(
            {"mcp": {"url": self.url, "transport": "streamable_http"}}
        )
        self.client = client
        async_tools = self.run_sync(client.get_tools())
        self.tools = [self.make_sync_tool(tool) for tool in async_tools]
        log.info("MCP tools loaded from %s: %s", self.url, [t.name for t in self.tools])
        return self.tools

    def make_sync_tool(self, async_tool) -> StructuredTool:
        """The adapters return coroutine-only tools; wrap them so `.invoke()` works from sync code."""

        def call(**kwargs):
            return self.run_sync(async_tool.ainvoke(kwargs))

        metadata = dict(async_tool.metadata or {})
        # Fail-safe: the adapter flattens the MCP tool annotations into metadata. Only an explicit
        # readOnlyHint=True skips the confirmation gate; False or missing (unknown) means "may mutate".
        metadata["side_effect"] = metadata.get("readOnlyHint") is not True

        return StructuredTool(
            name=async_tool.name,
            description=async_tool.description,
            args_schema=async_tool.args_schema,
            func=call,
            metadata=metadata,
        )

    def reset(self) -> None:
        """Drop the cached tool list (next call reconnects)."""
        self.tools = None


mcp_client = McpClient()

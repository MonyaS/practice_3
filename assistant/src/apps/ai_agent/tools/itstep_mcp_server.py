import asyncio
import os
import re
from typing import Any, cast

from config import MCP_HOST
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.sessions import create_session
from langchain_mcp_adapters.tools import _convert_call_tool_result
from mcp.types import EmbeddedResource, ImageContent

NonTextContent = ImageContent | EmbeddedResource


class ItStepMCPServer:
    type = "mcp"
    server_label = "itstep_mcp"
    auth_token = os.getenv("MCP_AUTH_TOKEN", default="ZnetMwOyJw4cvaaZSqrYI8tiZytm7xYccj/D47CaurJE9l/AseaBIowA5J612Kjv")

    def __init__(self, mcp_project: str = None):
        self.mcp_project = mcp_project
        match self.mcp_project:
            case "mcp_lbapi":
                self.server_host = f"{MCP_HOST.get()}/mcp/lbapi"
            case "mcp_sintegrum":
                self.server_host = f"{MCP_HOST.get()}/mcp/sintegrum"
            case _:
                self.server_host = f"{MCP_HOST.get()}/mcp"
        self.client = MultiServerMCPClient(
            {
                self.server_label: {
                    "transport": "streamable_http",
                    "url": f"{self.server_host}?token={self.auth_token}",
                },
            }
        )

    def get_tools(self) -> list[BaseTool]:
        # Get list of a tools
        tools_list = asyncio.run(self.client.get_tools())
        # Add sync execution for tool
        tools_list = [self.sync_tool_call(tool) for tool in tools_list]
        return tools_list

    def sync_tool_call(self, tool: BaseTool):
        """
        Add sync function execution for a tool
        Args:
            tool: tool object with async realization

        Returns:

        """

        def call_tool(
                **arguments: dict[str, Any],
        ) -> tuple[str | list[str], list[NonTextContent] | None]:
            async def _inner():
                # If a session is not provided, we will create one on the fly
                async with create_session(list(self.client.connections.values())[0]) as tool_session:
                    await tool_session.initialize()
                    call_tool_result = await cast("ClientSession", tool_session).call_tool(
                        tool.name,
                        arguments,
                    )
                    call_tool_result.content[0].text = call_tool_result.content[0].text.replace("\n", "")
                    call_tool_result.content[0].text = re.sub(r'\s+', ' ', call_tool_result.content[0].text).strip()
                return _convert_call_tool_result(call_tool_result)

            return asyncio.run(_inner())

        tool.func = call_tool
        return tool


mcp_tools = ItStepMCPServer()

if __name__ == "__main__":
    mcp_tools = mcp_tools.get_tools()
    print(mcp_tools)

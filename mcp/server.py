"""MCP server with a small set of mock tools and a RAG search tool."""

from __future__ import annotations

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from config import config
from logger import logger
from performance import performance_monitor
from tools import (
    CalculateChargeableWeightServices,
    GetAllBuyoutWebsitesServices,
    GetOrderInformationServices,
    GetPackageListServices,
    GetUserBalanceServices,
    VectorSearch,
)
from tools.abstract_tool import flatten_tool_args, load_description

TOOLS = [
    CalculateChargeableWeightServices,
    GetAllBuyoutWebsitesServices,
    GetOrderInformationServices,
    GetUserBalanceServices,
    GetPackageListServices,
    VectorSearch,
]


class ChatBotServer:
    """MCP server without client authorization (local use only)."""

    def __init__(self):
        """Initialize the MCP server."""
        config.validate_config()
        self.host = config.MCP_HOST
        self.port = config.MCP_PORT
        self.server = MCPServer(config.MCP_SERVER_NAME)
        self.register_tools()
        self.register_routes()
        logger.info("MCP Server initialized successfully")

    def register_tools(self) -> None:
        """Register all available tools. All six are read-only (no mutation on the mock backend
        or on rag); mark them so MCP clients don't gate them behind confirmation."""
        for tool_cls in TOOLS:
            self.server.add_tool(
                flatten_tool_args(tool_cls().run_tool),
                name=tool_cls.name,
                description=load_description(tool_cls.name),
                annotations=ToolAnnotations(read_only_hint=True),
            )
            logger.info(f"Registered tool: {tool_cls.name}")

    def register_routes(self) -> None:
        """Register custom routes."""

        @self.server.custom_route("/health", methods=["GET"])
        async def health_check(_: Request) -> JSONResponse:
            """Health check endpoint."""
            return JSONResponse(
                {
                    "status": "healthy",
                    "server": config.MCP_SERVER_NAME,
                    "version": "1.0.0",
                }
            )

        @self.server.custom_route("/info", methods=["GET"])
        async def server_info(_: Request) -> JSONResponse:
            """Server information endpoint."""
            try:
                tools_response = await self.server.list_tools()
                return JSONResponse(
                    {
                        "server": config.MCP_SERVER_NAME,
                        "version": "1.0.0",
                        "tools_count": len(tools_response),
                        "tools": [tool.name for tool in tools_response],
                        "uptime": performance_monitor.get_system_metrics().get(
                            "uptime_formatted", "unknown"
                        ),
                    }
                )
            except Exception as e:  # noqa: BLE001 - HTTP boundary
                logger.error(f"Error getting server info: {e}")
                raise HTTPException(status_code=500, detail="Internal server error")

        @self.server.custom_route("/metrics", methods=["GET"])
        async def performance_metrics(_: Request) -> JSONResponse:
            """Performance metrics endpoint."""
            try:
                return JSONResponse(
                    {
                        "performance_summary": performance_monitor.get_summary(),
                        "function_metrics": performance_monitor.get_metrics(),
                        "system_metrics": performance_monitor.get_system_metrics(),
                    }
                )
            except Exception as e:  # noqa: BLE001 - HTTP boundary
                logger.error(f"Error getting metrics: {e}")
                raise HTTPException(status_code=500, detail="Internal server error")

    def run(self) -> None:
        """Run the MCP server."""

        logger.info(f"Starting MCP server on {self.host}:{self.port}")
        try:
            self.server.run(
                transport="streamable-http",
                json_response=True,
                host=self.host,
                port=self.port,
            )
        except Exception as e:
            logger.error(f"Failed to start server: {e}")
            raise


def main() -> None:
    """Main entry point."""
    try:
        server = ChatBotServer()
        server.run()
    except KeyboardInterrupt:
        logger.info("Server stopped by user")
    except Exception as e:
        logger.error(f"Server error: {e}")
        raise


if __name__ == "__main__":
    main()

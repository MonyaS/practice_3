"""Utility functions for the MCP server."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from logger import logger


def format_error_response(
    error: Exception, function_name: str, function_params: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Format error response with consistent structure."""
    error_response: dict[str, Any] = {
        "code": "error",
        "message": str(error),
        "function": function_name,
        "timestamp": datetime.now(UTC).isoformat(),
    }

    if function_params:
        error_response["function_params"] = function_params

    logger.error(f"Error in {function_name}: {error}", exc_info=True)
    return error_response

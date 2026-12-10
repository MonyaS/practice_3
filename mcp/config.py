from __future__ import annotations

import os

from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class Config:
    """Application configuration."""

    # RAG service (outgoing requests only)
    RAG_BASE_URL: str = os.getenv("RAG_BASE_URL", "http://127.0.0.1:3010")
    RAG_API_TOKEN: str = os.getenv("RAG_API_TOKEN", "")
    RAG_TIMEOUT: float = float(os.getenv("RAG_TIMEOUT", "60"))
    MCP_RAG_TASK_NAME: str = os.getenv("MCP_RAG_TASK_NAME", "")

    # Server Configuration
    MCP_SERVER_NAME: str = os.getenv("MCP_SERVER_NAME", "agent_mcp")
    MCP_HOST: str = os.getenv("MCP_HOST", "127.0.0.1")
    MCP_PORT: int = int(os.getenv("MCP_PORT", "8013"))

    # Optional JSON file that overrides the static mocks (see mocks/__init__.py)
    MCP_DATA_SOURCE: str = os.getenv("MCP_DATA_SOURCE", "")

    # Logging Configuration
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_TO_FILE: bool = os.getenv("LOG_TO_FILE", "false").lower() in (
        "1",
        "true",
        "yes",
    )

    @classmethod
    def validate_config(cls) -> None:
        """Validate required configuration values."""
        if not cls.MCP_RAG_TASK_NAME:
            raise ValueError("MCP_RAG_TASK_NAME environment variable is required")
        if not cls.RAG_API_TOKEN:
            raise ValueError("RAG_API_TOKEN environment variable is required")


# Global configuration instance
config = Config()

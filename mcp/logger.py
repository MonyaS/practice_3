"""Logging configuration for the MCP ChatBot."""

import logging
import sys
from pathlib import Path

from config import config


def setup_logging() -> logging.Logger:
    """Setup application logging."""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]

    # File log is optional: in k8s logs go to stdout only (LOG_TO_FILE=false, the default)
    if config.LOG_TO_FILE:
        logs_dir = Path("logs")
        logs_dir.mkdir(exist_ok=True)
        handlers.insert(0, logging.FileHandler(logs_dir / "mcp_chatbot.log"))

    # Configure root logger
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
    )

    # Create application logger
    logger = logging.getLogger("mcp_chatbot")

    # Set specific log levels for external libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)
    logging.getLogger("mcp").setLevel(logging.INFO)

    return logger


# Global logger instance
logger = setup_logging()

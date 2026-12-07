from __future__ import annotations

import json
import os
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name: str, default: str = "") -> list[str]:
    return [
        item.strip() for item in os.getenv(name, default).split(",") if item.strip()
    ]


# General
# "local" / "dev" run the Flask dev server; anything else, including unset, runs waitress (safe default).
ENV = os.getenv("ENV", "")
DEBUG = env_bool("DEBUG", False)
PORT = int(os.getenv("PORT", "3009"))
AUTHORIZATION_TOKEN = os.getenv("AUTHORIZATION_TOKEN", "")

# Main SQL Db (MySQL, pymysql). DATABASE_URL wins; otherwise the DSN is built from DB_* parts.
DB_HOST = os.getenv("DB_HOST", "")
DB_PORT = os.getenv("DB_PORT", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_USERNAME = os.getenv("DB_USERNAME", "")
DB_NAME = os.getenv("DB_NAME", "")


class ConfigError(RuntimeError):
    pass


def build_database_url() -> str:
    """DATABASE_URL wins; otherwise build the DSN from DB_* parts and fail fast when one is missing."""
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    required = {
        "DB_HOST": DB_HOST,
        "DB_PORT": DB_PORT,
        "DB_NAME": DB_NAME,
        "DB_USERNAME": DB_USERNAME,
    }  # the password may be empty (passwordless local DB)
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise ConfigError(
            f"Database is not configured: set DATABASE_URL or all of DB_*; missing {missing}"
        )
    return (
        f"mysql+pymysql://{quote_plus(DB_USERNAME)}:{quote_plus(DB_PASSWORD)}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )


DATABASE_URL = build_database_url()

# LLM. openai is the default provider; gemini / anthropic are optional extras.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "60"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "3"))
# Price per 1M tokens: {"model-name": {"input": 0.15, "output": 0.6}}. Unknown model -> budget by tokens only.
MODEL_PRICES: dict = json.loads(os.getenv("MODEL_PRICES", "{}"))

# MCP server (no authorization, see mcp-rework.md)
MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:8003/mcp")
MCP_TIMEOUT_S = float(os.getenv("MCP_TIMEOUT_S", "30"))

# Agent loop limits
MAX_STEPS = int(os.getenv("MAX_STEPS", "8"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "50000"))
BUDGET_USD = float(os.getenv("BUDGET_USD", "0"))  # 0 = no money limit
TOOL_TIMEOUT_S = float(os.getenv("TOOL_TIMEOUT_S", "20"))
REQUEST_TIMEOUT_S = float(os.getenv("REQUEST_TIMEOUT_S", "120"))
TOOL_RETRY_BACKOFF = [1, 2, 4]
# Fault injection for tests/demos: timeout,503,429,schema,dup,403 (code flag, not a prompt)
FAULTS = env_list("FAULTS")

# Prompt / trace
SYSTEM_PROMPT_PATH = os.getenv(
    "SYSTEM_PROMPT_PATH",
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "..",
        "..",
        "prompts",
        "system",
        "v1.md",
    ),
)
TRACE_DIR = os.getenv(
    "TRACE_DIR",
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "evals", "results"
    ),
)

# Memory
FACT_TTL_DAYS = int(os.getenv("FACT_TTL_DAYS", "30"))
FACTS_IN_PROMPT = int(os.getenv("FACTS_IN_PROMPT", "10"))
SUMMARY_TRIGGER_TOKENS = int(os.getenv("SUMMARY_TRIGGER_TOKENS", "4000"))
SUMMARY_KEEP_MESSAGES = int(os.getenv("SUMMARY_KEEP_MESSAGES", "6"))

ORDER_FOR_PROMPTS = ["uk", "ru", "en"]

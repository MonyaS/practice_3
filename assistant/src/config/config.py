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
# "local" / "dev" run uvicorn on 127.0.0.1 with reload; anything else, including unset, binds 0.0.0.0 without reload (safe default).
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
# Price per 1M tokens (USD): {"model-name": {"input": 0.15, "output": 0.6, "cache": 0.075}}.
# Built-in table = approximate public list prices, so the models we actually run (the default
# FALLBACK_MODEL included) are always priced and `assistant.daily_budget_usd` can trigger for them.
# MODEL_PRICES in the env overrides/extends it per model. A model missing from the table is charged
# $0 and reported loudly (log.error + budget_price_missing_total), see debug_middleware.calculate_cost.
DEFAULT_MODEL_PRICES: dict = {
    "gemini-3.6-flash": {"input": 0.30, "output": 2.50, "cache": 0.075},
    "gpt-4o": {"input": 2.50, "output": 10.0, "cache": 1.25},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60, "cache": 0.075},
    # developers.openai.com/api/docs/pricing, checked 2026-12-10
    "gpt-6-luna": {"input": 0.10, "output": 0.50, "cache": 0.01},
}
MODEL_PRICES: dict = {
    **DEFAULT_MODEL_PRICES,
    **json.loads(os.getenv("MODEL_PRICES", "{}")),
}

# MCP server (no authorization, see mcp-rework.md)
MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:8013/mcp")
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

# Redis (rate limit, daily budget, response cache, jobs). Counters live only here; MySQL keeps just the per-assistant limits.
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
# Defaults for assistants whose rate_limit_per_min / daily_budget_usd is NULL in the DB. 0 = unlimited.
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
DAILY_BUDGET_USD = float(os.getenv("DAILY_BUDGET_USD", "0"))
DAILY_BUDGET_TOKENS = int(
    os.getenv("DAILY_BUDGET_TOKENS", "0")
)  # used when the model price is unknown
ALERT_BUDGET_RATIO = float(os.getenv("ALERT_BUDGET_RATIO", "0.8"))
# Response cache: only for runs whose every executed tool is in CACHEABLE_TOOLS (read-only, deterministic).
CACHE_TTL_S = int(os.getenv("CACHE_TTL_S", "300"))
CACHE_VERSION = os.getenv(
    "CACHE_VERSION", "1"
)  # bump to invalidate everything (prompt/tool changes)
CACHEABLE_TOOLS = env_list(
    "CACHEABLE_TOOLS",
    "search_in_knowledge_base,calculate_chargeable_weight,get_all_buyout_websites",
)
JOB_TTL_S = int(os.getenv("JOB_TTL_S", "3600"))
STREAM_CHUNK_DELAY_S = float(os.getenv("STREAM_CHUNK_DELAY_S", "0.02"))
# Fallback LLM (Gemini is fixed as the second provider). Active only with GEMINI_API_KEY set and a
# non-Gemini primary; empty FALLBACK_MODEL = no fallback.
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "gemini-3.6-flash")

# Trace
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

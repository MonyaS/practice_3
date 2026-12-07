"""
Conftest for src/tests/ unit tests.

Stubs third-party / itstep packages that are network- or env-bound so that unit
tests in this directory can run without a live server or installed itstep packages.
langchain_core and langchain_google_genai are real project dependencies and are
expected to be present in the CI venv (pdm install --dev).

Why each stub is needed:
  itstep_logger    — calls a custom logging backend at import time via get_logger()
  itstep_neuro_client — connects to the neuro service; NeuroService.add_logs is HTTP
  config           — reads NEURO_HOST / NEURO_TOKEN via getenv.Env which requires the
                     custom PyPI package `getenv`; stubs let us skip env-var setup
"""
from __future__ import annotations

import sys
import types
from dataclasses import dataclass, field
from pathlib import Path
from unittest.mock import MagicMock

# Add src/ to sys.path so tests can import as "from apps.* import …"
# (mirrors the way developers run pytest from the src/ directory).
_src = Path(__file__).resolve().parent.parent
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

# --- itstep_logger -------------------------------------------------------
_logger_stub = types.ModuleType("itstep_logger")
_logger_stub.get_logger = MagicMock(return_value=MagicMock())
sys.modules.setdefault("itstep_logger", _logger_stub)

# --- itstep_neuro_client -------------------------------------------------
# Provide a real dataclass matching the fields used in neuro_usage_logger.py
# so that assertions on field values work without the real package.
@dataclass
class LogRequest:
    """Minimal stand-in matching itstep_neuro_client.LogRequest field layout."""
    service: str
    model: str
    prompt: str
    response: str
    status: str
    project_id: int | None = None
    branch_id: int | None = None
    use_cache: bool = False
    config: dict = field(default_factory=dict)
    tokens: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    usage: dict = field(default_factory=dict)


_neuro_stub = types.ModuleType("itstep_neuro_client")
_neuro_stub.LogRequest = LogRequest
_neuro_stub.NeuroService = MagicMock()
sys.modules.setdefault("itstep_neuro_client", _neuro_stub)

# --- config --------------------------------------------------------------
# NEURO_HOST and NEURO_TOKEN have no default in config.py; stub the whole
# module so no environment variables are needed.
_config_stub = MagicMock()
_config_stub.NEURO_HOST.get.return_value = "http://neuro.local"
_config_stub.NEURO_TOKEN.get.return_value = "stub-token"
_config_stub.projectId.get.return_value = 90
sys.modules.setdefault("config", _config_stub)

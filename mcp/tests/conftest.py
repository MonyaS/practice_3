"""Test configuration: required env vars must be set before `config` is imported."""

import os

os.environ.setdefault("MCP_RAG_TASK_NAME", "test-kb")
os.environ.setdefault("RAG_API_TOKEN", "test-rag-token")

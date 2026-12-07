"""DATABASE_URL is expanded into the per-field DB_* variables the config reads."""

from __future__ import annotations

import importlib
import os
from unittest import mock

import pytest

import config.config as config_module

URL_VARS = ("DATABASE_URL",)
FIELD_VARS = ("DB_DRIVER", "DB_HOST", "DB_PORT", "DB_USERNAME", "DB_PASSWORD", "DB_NAME")


@pytest.fixture
def clean_env():
    env = {k: v for k, v in os.environ.items() if k not in URL_VARS + FIELD_VARS}
    with mock.patch.dict(os.environ, env, clear=True):
        yield os.environ


def test_database_url_is_expanded(clean_env):
    clean_env["DATABASE_URL"] = "postgresql://rag_user:p%40ss%3Aw%2Frd@db.internal:6432/ragdb"
    config_module.expand_connection_urls()
    assert clean_env["DB_DRIVER"] == "postgresql+psycopg"
    assert clean_env["DB_HOST"] == "db.internal"
    assert clean_env["DB_PORT"] == "6432"
    assert clean_env["DB_USERNAME"] == "rag_user"
    assert clean_env["DB_PASSWORD"] == "p@ss:w/rd"
    assert clean_env["DB_NAME"] == "ragdb"


def test_database_url_defaults_port(clean_env):
    clean_env["DATABASE_URL"] = "postgresql+psycopg://u:p@host/db"
    config_module.expand_connection_urls()
    assert clean_env["DB_PORT"] == "5432"


def test_url_wins_over_per_field_variables(clean_env):
    clean_env["DB_HOST"] = "old-host"
    clean_env["DATABASE_URL"] = "postgresql://u:p@new-host:5432/db"
    config_module.expand_connection_urls()
    assert clean_env["DB_HOST"] == "new-host"


def test_without_url_per_field_variables_are_untouched(clean_env):
    clean_env["DB_HOST"] = "keep-me"
    config_module.expand_connection_urls()
    assert clean_env["DB_HOST"] == "keep-me"
    assert "DB_DRIVER" not in clean_env


def test_module_import_expands_url(clean_env):
    clean_env["DATABASE_URL"] = "postgresql://u:p@imported-host:5432/db"
    importlib.reload(config_module)
    assert clean_env["DB_HOST"] == "imported-host"


def test_local_model_settings():
    assert config_module.EMBEDDING_MODEL == "BAAI/bge-m3"
    assert config_module.RERANKER_MODEL == "BAAI/bge-reranker-v2-m3"
    assert config_module.VECTOR_SIZE == 1024
    assert config_module.RERANKER_CANDIDATES == 20
    assert config_module.RERANKER_SCORE_THRESHOLD == 0.51

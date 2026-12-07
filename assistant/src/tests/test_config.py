from __future__ import annotations

import pytest

from config import config


def set_parts(monkeypatch, **parts):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for name in ("HOST", "PORT", "NAME", "USERNAME", "PASSWORD"):
        monkeypatch.setattr(config, f"DB_{name}", parts.get(name, ""))


def test_dsn_is_built_with_a_quoted_password(monkeypatch):
    set_parts(
        monkeypatch,
        HOST="db",
        PORT="3306",
        NAME="app",
        USERNAME="u",
        PASSWORD="p@ss/w:rd",
    )
    assert (
        config.build_database_url() == "mysql+pymysql://u:p%40ss%2Fw%3Ard@db:3306/app"
    )


def test_missing_db_parts_fail_fast(monkeypatch):
    set_parts(monkeypatch, HOST="db")
    with pytest.raises(config.ConfigError, match="DB_PORT"):
        config.build_database_url()


def test_database_url_wins(monkeypatch):
    set_parts(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    assert config.build_database_url() == "sqlite://"

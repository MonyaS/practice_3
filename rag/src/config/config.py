from __future__ import annotations

import os
from urllib.parse import unquote, urlsplit

from getenv import Env

Env.set_prefix("")


def expand_connection_urls() -> None:
    """Accept a single-line DATABASE_URL and expand it into the per-field DB_* variables.

    Ops hands the service one secret per dependency instead of host/port/user/password
    quintuples. A URL, when set, wins over the per-field variables; without it the per-field
    variables (or their defaults) apply.
    """
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        # postgresql://user:pass@host:5432/dbname  (postgresql+psycopg:// is accepted too)
        u = urlsplit(db_url)
        os.environ["DB_DRIVER"] = "postgresql+psycopg"
        os.environ["DB_HOST"] = u.hostname or ""
        os.environ["DB_PORT"] = str(u.port or 5432)
        os.environ["DB_USERNAME"] = unquote(u.username or "")
        os.environ["DB_PASSWORD"] = unquote(u.password or "")
        os.environ["DB_NAME"] = u.path.lstrip("/")


expand_connection_urls()

environment = Env("ENV", default="local")
debug = Env("DEBUG", type=bool, default=False)

port = Env("PORT", type=int, default=3010)
project = Env("PROJECT", default="rag")

# PostgreSQL (DATABASE_URL expanded above, or the per-field variables)
DB_HOST = Env("DB_HOST", default="localhost").get()
DB_PORT = Env("DB_PORT", default="5432").get()
DB_USERNAME = Env("DB_USERNAME", default="rag").get()
DB_PASSWORD = Env("DB_PASSWORD", default="").get()
DB_NAME = Env("DB_NAME", default="rag").get()

# pgvector table with the document chunks (see DocumentChunkModel).
VECTOR_TABLE_NAME = "document_chunks"

# Local models (CPU). VECTOR_SIZE is the model's dimension and the width of
# document_chunks.embedding - changing the model needs a migration and a full re-ingest.
EMBEDDING_MODEL = "BAAI/bge-m3"
VECTOR_SIZE = 1024
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"

# How many vector-search candidates go to the reranker; search time grows with this number.
RERANKER_CANDIDATES = Env("RERANKER_CANDIDATES", type=int, default=20).get()
# Minimum reranker relevance (sigmoid of the logit, 0..1).
RERANKER_SCORE_THRESHOLD = Env("RERANKER_SCORE_THRESHOLD", type=float, default=0.51).get()

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

"""document_chunks: pgvector table for the embedded chunks (replaces Milvus)

Revision ID: 0003
Revises: 45126ff599ad
Create Date: 2026-09-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "45126ff599ad"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Needs the pgvector extension to be available on the server (image pgvector/pgvector locally;
    # on managed PostgreSQL it has to be installed/allowed by the DBA).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Early builds of this branch created the table at runtime without the FK / indexes / source
    # column. It only holds derived data (documents are re-ingested after the move from Milvus).
    op.execute("DROP TABLE IF EXISTS document_chunks")

    # Column names id / content / embedding / langchain_metadata are PGVectorStore's defaults.
    op.create_table(
        "document_chunks",
        sa.Column("langchain_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column(
            "doc_id", sa.String(36), sa.ForeignKey("documents.doc_id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("task_id", sa.String(36), nullable=False),
        sa.Column("external_id", sa.String(100), nullable=True),
        sa.Column("source", sa.String(512), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("langchain_metadata", sa.JSON(), nullable=True),
    )
    # Search always filters by task_id, re-ingest / cascade delete / stitching go by doc_id.
    # No ANN (HNSW) index on purpose: at the current volume an exact scan within one task is fast
    # and exact, while HNSW + WHERE task_id filters *after* the index scan and may return fewer
    # than k rows. Revisit (hnsw vector_cosine_ops + hnsw.iterative_scan) when tasks grow large.
    op.create_index("ix_document_chunks_task_id", "document_chunks", ["task_id"])
    op.create_index("ix_document_chunks_doc_id", "document_chunks", ["doc_id"])


def downgrade() -> None:
    op.drop_table("document_chunks")

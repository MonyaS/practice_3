"""Local bge-m3 embeddings (vector(1024)), single search mode, documents.content_hash

- knowledge_base.mode is dropped (search always returns whole documents)
- documents.content_hash (sha256 of the indexed text) is added for idempotent ingest
- document_chunks.embedding: vector(1536) (OpenAI) -> vector(1024) (BAAI/bge-m3)

Vectors of different models are not comparable, so the chunks are TRUNCATEd and every document
that had been indexed is flagged `failed` until it is ingested again. Re-ingest all corpora
after the upgrade. The downgrade has the same effect: chunks are derived data and are lost
(re-ingest restores them), the dropped `mode` column comes back as 'internal' for every row.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-07

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REINGEST_ERROR = "Embedding model changed: re-submit the document."


def switch_model(dimensions: int) -> None:
    op.execute("TRUNCATE document_chunks")
    op.execute(f"ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector({dimensions})")
    op.execute(
        "UPDATE documents SET status = 'failed', chunks_count = 0, "
        f"error = '{REINGEST_ERROR}', updated_at = now() at time zone 'utc' "
        "WHERE chunks_count > 0 OR status IN ('done', 'pending', 'processing')"
    )


def upgrade() -> None:
    # The `deleting` status no longer exists: finish the removals the consumer had not completed
    op.execute("DELETE FROM documents WHERE status = 'deleting'")
    op.drop_column("knowledge_base", "mode")
    op.add_column("documents", sa.Column("content_hash", sa.String(64), nullable=True))
    switch_model(1024)


def downgrade() -> None:
    switch_model(1536)
    op.drop_column("documents", "content_hash")
    op.add_column("knowledge_base", sa.Column("mode", sa.String(10), nullable=True))
    op.execute("UPDATE knowledge_base SET mode = 'internal'")
    op.alter_column("knowledge_base", "mode", existing_type=sa.String(10), nullable=False)

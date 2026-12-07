"""document_chunks.embedding: vector(1536) for OpenAI text-embedding-3-small (was bge-m3, 1024)

Revision ID: 0004
Revises: 0003
Create Date: 2026-09-29

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REINGEST_ERROR = "Embedding model changed: re-submit the document."


def _switch_model(dimensions: int) -> None:
    # Vectors of different models are not comparable (and have a different width), so the old
    # chunks are dropped and every document is flagged for re-ingest instead of staying "done"
    # with nothing to find.
    op.execute("TRUNCATE document_chunks")
    op.execute(f"ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector({dimensions})")
    op.execute(
        "UPDATE documents SET status = 'failed', chunks_count = 0, "
        f"error = '{REINGEST_ERROR}', updated_at = now() at time zone 'utc' "
        "WHERE chunks_count > 0 OR status IN ('done', 'pending', 'processing')"
    )


def upgrade() -> None:
    _switch_model(1536)


def downgrade() -> None:
    _switch_model(1024)

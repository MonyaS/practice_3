"""add assistant max_completion_tokens

Revision ID: c41d7b9e0a52
Revises: f3d81c2a94be
Create Date: 2026-09-10 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c41d7b9e0a52"
down_revision: str | Sequence[str] | None = "f3d81c2a94be"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "assistants", sa.Column("max_completion_tokens", sa.Integer(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("assistants", "max_completion_tokens")

"""add assistant type

Revision ID: f3d81c2a94be
Revises: 7dbfbdfdfade
Create Date: 2026-07-08 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3d81c2a94be"
down_revision: str | Sequence[str] | None = "7dbfbdfdfade"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "assistants", sa.Column("assistant_type", sa.String(length=50), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("assistants", "assistant_type")

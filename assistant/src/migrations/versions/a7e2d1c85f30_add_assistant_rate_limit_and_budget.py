"""add assistant rate_limit_per_min and daily_budget_usd

Revision ID: a7e2d1c85f30
Revises: c41d7b9e0a52
Create Date: 2026-12-09 12:00:00.000000

Both nullable without default: NULL means "use RATE_LIMIT_PER_MIN / DAILY_BUDGET_USD from env",
so existing rows stay valid and need no backfill.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7e2d1c85f30"
down_revision: str | Sequence[str] | None = "c41d7b9e0a52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "assistants", sa.Column("rate_limit_per_min", sa.Integer(), nullable=True)
    )
    op.add_column(
        "assistants", sa.Column("daily_budget_usd", sa.Float(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("assistants", "daily_budget_usd")
    op.drop_column("assistants", "rate_limit_per_min")

"""add celery beat schedule

Revision ID: 36eb80bbe75d
Revises: a5671d9fd9a7
Create Date: 2026-06-09 12:12:37.223050

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "36eb80bbe75d"
down_revision: str | Sequence[str] | None = "8989349c229e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "celery_interval_schedule",
        sa.Column("id", mysql.INTEGER(), primary_key=True, autoincrement=True),
        sa.Column("every", mysql.INTEGER(), nullable=False),
        sa.Column("period", mysql.VARCHAR(length=24), nullable=True),
        mysql_engine="InnoDB",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_default_charset="utf8mb4",
        if_not_exists=True,
    )

    op.create_table(
        "celery_crontab_schedule",
        sa.Column("id", mysql.INTEGER(), primary_key=True, autoincrement=True),
        sa.Column("minute", mysql.VARCHAR(length=240)),
        sa.Column("hour", mysql.VARCHAR(length=96)),
        sa.Column("day_of_week", mysql.VARCHAR(length=64)),
        sa.Column("day_of_month", mysql.VARCHAR(length=124)),
        sa.Column("month_of_year", mysql.VARCHAR(length=64)),
        sa.Column("timezone", mysql.VARCHAR(length=64)),
        mysql_engine="InnoDB",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_default_charset="utf8mb4",
        if_not_exists=True,
    )

    op.create_table(
        "celery_solar_schedule",
        sa.Column("id", mysql.INTEGER(), primary_key=True, autoincrement=True),
        sa.Column("event", mysql.VARCHAR(length=24)),
        sa.Column("latitude", mysql.FLOAT()),
        sa.Column("longitude", mysql.FLOAT()),
        mysql_engine="InnoDB",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_default_charset="utf8mb4",
        if_not_exists=True,
    )

    op.create_table(
        "celery_periodic_task",
        sa.Column("id", mysql.INTEGER(), primary_key=True, autoincrement=True),
        sa.Column("name", mysql.VARCHAR(length=255), unique=True),
        sa.Column("task", mysql.VARCHAR(length=255)),
        sa.Column("interval_id", mysql.INTEGER()),
        sa.Column("crontab_id", mysql.INTEGER()),
        sa.Column("solar_id", mysql.INTEGER()),
        sa.Column("args", mysql.TEXT()),
        sa.Column("kwargs", mysql.TEXT()),
        sa.Column("queue", mysql.VARCHAR(length=255)),
        sa.Column("exchange", mysql.VARCHAR(length=255)),
        sa.Column("routing_key", mysql.VARCHAR(length=255)),
        sa.Column("priority", mysql.INTEGER()),
        sa.Column("expires", mysql.DATETIME()),
        sa.Column("one_off", mysql.TINYINT(display_width=1)),
        sa.Column("start_time", mysql.DATETIME()),
        sa.Column("enabled", mysql.TINYINT(display_width=1)),
        sa.Column("last_run_at", mysql.DATETIME()),
        sa.Column(
            "total_run_count", mysql.INTEGER(), nullable=False, server_default="0"
        ),
        sa.Column("date_changed", mysql.DATETIME()),
        sa.Column("description", mysql.TEXT()),
        mysql_engine="InnoDB",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_default_charset="utf8mb4",
        if_not_exists=True,
    )

    op.create_table(
        "celery_periodic_task_changed",
        sa.Column("id", mysql.INTEGER(), primary_key=True, autoincrement=True),
        sa.Column("last_update", mysql.DATETIME(), nullable=False),
        mysql_engine="InnoDB",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_default_charset="utf8mb4",
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_table("celery_periodic_task_changed", if_exists=True)
    op.drop_table("celery_periodic_task", if_exists=True)
    op.drop_table("celery_solar_schedule", if_exists=True)
    op.drop_table("celery_crontab_schedule", if_exists=True)
    op.drop_table("celery_interval_schedule", if_exists=True)

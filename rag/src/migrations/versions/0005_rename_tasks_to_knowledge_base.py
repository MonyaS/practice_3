"""Rename the tasks domain to knowledge_base: table tasks -> knowledge_base, task_id -> knowledge_base_id

Only RENAMEs (types / nullability / data are untouched). Names of the PK, FK and indexes
are the ones PostgreSQL / SQLAlchemy generated in 0001 and 0003.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-11

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (old, new) index names
INDEXES = [
    ("ix_tasks_name", "ix_knowledge_base_name"),
    ("ix_tasks_external_id", "ix_knowledge_base_external_id"),
    ("ix_documents_task_id", "ix_documents_knowledge_base_id"),
    ("ix_document_chunks_task_id", "ix_document_chunks_knowledge_base_id"),
]


def rename(
    old_table: str,
    new_table: str,
    old_column: str,
    new_column: str,
    old_fk: str,
    new_fk: str,
    old_pk: str,
    new_pk: str,
    indexes: list[tuple[str, str]],
) -> None:
    op.execute(f"ALTER TABLE {old_table} RENAME TO {new_table}")
    op.execute(f"ALTER TABLE {new_table} RENAME COLUMN {old_column} TO {new_column}")
    op.execute(f"ALTER TABLE documents RENAME COLUMN {old_column} TO {new_column}")
    op.execute(f"ALTER TABLE document_chunks RENAME COLUMN {old_column} TO {new_column}")
    op.execute(f"ALTER TABLE {new_table} RENAME CONSTRAINT {old_pk} TO {new_pk}")
    op.execute(f"ALTER TABLE documents RENAME CONSTRAINT {old_fk} TO {new_fk}")
    for old_index, new_index in indexes:
        op.execute(f"ALTER INDEX {old_index} RENAME TO {new_index}")


def upgrade() -> None:
    rename(
        "tasks",
        "knowledge_base",
        "task_id",
        "knowledge_base_id",
        "documents_task_id_fkey",
        "documents_knowledge_base_id_fkey",
        "tasks_pkey",
        "knowledge_base_pkey",
        INDEXES,
    )


def downgrade() -> None:
    rename(
        "knowledge_base",
        "tasks",
        "knowledge_base_id",
        "task_id",
        "documents_knowledge_base_id_fkey",
        "documents_task_id_fkey",
        "knowledge_base_pkey",
        "tasks_pkey",
        [(new, old) for old, new in INDEXES],
    )

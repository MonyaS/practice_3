import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, text

# Import models so autogenerate sees them in Base.metadata
import apps.documents.models  # noqa: E402,F401
import apps.knowledge_base.models  # noqa: E402,F401
from sql_services.db import DATABASE_URI, Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Session-level PostgreSQL advisory lock, so that several processes running
# `alembic upgrade head` at the same time are serialized instead of racing on
# the alembic_version table and the DDL.
#
# The deployment pipeline has no way to run a one-off Job before the rollout, so
# every container (API and consumer alike) applies migrations at start. Without
# this lock that is only safe with a single replica; with it, any number of
# pods may start simultaneously - the first one migrates, the rest wait and
# then find the schema already at head.
#
# Arbitrary but fixed constant: it only has to be the same in every process.
MIGRATION_LOCK_ID = 727324101


def run_migrations_offline() -> None:
    context.configure(
        url=DATABASE_URI,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(DATABASE_URI)

    # The lock lives on its own AUTOCOMMIT connection: alembic manages the
    # transaction on the migration connection itself, and holding the lock there
    # would collide with that.
    lock_connection = connectable.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        # Blocks until the lock is free. Released explicitly below, and by the
        # server anyway as soon as this session ends (including on a crash).
        lock_connection.execute(text("SELECT pg_advisory_lock(:lock_id)"), {"lock_id": MIGRATION_LOCK_ID})

        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
            )

            with context.begin_transaction():
                context.run_migrations()
    finally:
        try:
            lock_connection.execute(
                text("SELECT pg_advisory_unlock(:lock_id)"), {"lock_id": MIGRATION_LOCK_ID}
            )
        finally:
            lock_connection.close()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

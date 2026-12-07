"""Celery beat scheduler that survives temporary database outages.

The stock ``celery_sqlalchemy_scheduler.DatabaseScheduler`` hits MySQL on every
beat tick (to check ``celery_periodic_task_changed``) and at startup (to create
tables). Any connection error propagates out of the tick and kills the beat
process — so a short DB downtime or DNS blip stops all scheduling.

This subclass swallows transient DB errors: it keeps firing the last-known
schedule from memory, retries on the next tick, and resumes normal syncing once
the database is reachable again.
"""

import time

import sqlalchemy.exc
from celery.utils.log import get_logger
from celery_sqlalchemy_scheduler.schedulers import DatabaseScheduler

logger = get_logger(__name__)

# Errors that mean the DB is temporarily unreachable (outage, restart, DNS).
_DB_ERRORS = (
    sqlalchemy.exc.OperationalError,
    sqlalchemy.exc.InterfaceError,
    sqlalchemy.exc.DBAPIError,
)


class ResilientDatabaseScheduler(DatabaseScheduler):
    #: seconds to wait between retries while the DB is unreachable at startup
    startup_retry_seconds = 5

    def __init__(self, *args, **kwargs):
        # Engine setup + create_all() happen here and touch the DB, so keep
        # retrying until it is reachable instead of crashing the beat process.
        while True:
            try:
                super().__init__(*args, **kwargs)
                return
            except _DB_ERRORS as exc:
                logger.warning(
                    "Beat: DB unavailable during startup (%s); retrying in %ss",
                    exc, self.startup_retry_seconds,
                )
                time.sleep(self.startup_retry_seconds)

    @property
    def schedule(self):
        # Wraps the parent property, which checks for changes and reloads the
        # schedule from the DB on every tick.
        try:
            return DatabaseScheduler.schedule.fget(self)
        except _DB_ERRORS as exc:
            logger.warning(
                "Beat: DB unavailable during schedule refresh (%s); keeping "
                "last-known schedule, will retry next tick", exc,
            )
            # Force a full reload once the DB comes back.
            self._initial_read = True
            self._last_timestamp = None
            return self._schedule or {}

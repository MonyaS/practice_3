import pytz
import sentry_sdk
from celery import Celery
from celery.signals import beat_init, celeryd_init
from celery.utils.log import get_task_logger
from itstep_redis.redis_config import UnixSocketConfig
from sentry_sdk.integrations.celery import CeleryIntegration

from config import environment, sentryDsn
from sql_services.models import MYSQL_URI

logger = get_task_logger(__name__)


def _init_sentry(**_):
    # traces_sample_rate=1.0: every task becomes a Sentry transaction (start time,
    # duration, args). enable_logs=True: task logger.* calls flow to Sentry Logs
    # ("что делала"). monitor_beat_tasks: track scheduled runs. Errors auto-captured.
    sentry_sdk.init(
        dsn=sentryDsn.get(),
        environment=environment.get(),
        integrations=[CeleryIntegration(monitor_beat_tasks=True)],
        traces_sample_rate=1.0,
        enable_logs=True,
        send_default_pii=True,
    )


# Init in worker/beat processes (prefork forks after import, so signals are correct).
celeryd_init.connect(_init_sentry)
beat_init.connect(_init_sentry)
REDIS_URI = f"redis+socket://{UnixSocketConfig.CACHE_REDIS_SOCKER}?virtual_host={UnixSocketConfig.CACHE_REDIS_DB}"

# Initialize Celery
celery_app = Celery(
    "assistant_app",
    broker=REDIS_URI,
    backend=REDIS_URI
)
celery_app.autodiscover_tasks(['celery_service.tasks'])
# Configure Celery to use the SQLAlchemy scheduler.
# ResilientDatabaseScheduler keeps beat alive through temporary DB outages
# instead of letting a connection error crash the process.
celery_app.conf.update(
    beat_scheduler='celery_service.resilient_scheduler:ResilientDatabaseScheduler',
    beat_dburi=MYSQL_URI,
    # Beat loop resolution: also how often celery_periodic_task_changed is polled.
    # Keep it <= your smallest task period (raising it reduces DB polling).
    beat_max_loop_interval=60,
    beat_schedule_filename='celerybeat-schedule',
    timezone=pytz.UTC, enable_utc=True
)



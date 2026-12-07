from celery.utils.log import get_task_logger

from celery_service.celery_service import celery_app
from celery_service.services import logbook_analyze

logger = get_task_logger(__name__)


@celery_app.task(name='celery_service.tasks.trigger_logbook_analyze')
def trigger_logbook_analyze(**kwargs):
    logbook_analyze(**kwargs)


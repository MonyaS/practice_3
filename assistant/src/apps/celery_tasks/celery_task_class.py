import json
from typing import Dict

from celery_sqlalchemy_scheduler.models import PeriodicTask

from apps.celery_tasks.sql_service import add_periodic_task, get_periodic_task_by_id, \
    get_periodic_tasks_from_filters
from apps.general.utils import get_list_with_pagination


class CeleryTask:

    def __init__(self, task_id, name, task, crontab=None, interval=None, args=None,
                 kwargs=None, queue=None, enabled=True, one_off=False,
                 last_run_at=None, total_run_count=0, description="", expires=None):
        self.task_id = task_id
        self.name = name
        self.task = task
        self.crontab = crontab
        self.interval = interval
        self.args = args if args is not None else []
        self.kwargs = kwargs if kwargs is not None else {}
        self.queue = queue
        self.enabled = enabled
        self.one_off = one_off
        self.expires = expires
        self.last_run_at = last_run_at
        self.total_run_count = total_run_count
        self.description = description

    @classmethod
    def create_task(cls, data: Dict):
        """
        Create periodic celery task
        :param data:
        :return:
        """
        task_id = add_periodic_task(data)
        task = get_periodic_task_by_id(task_id)

        return cls.from_db_data(task)

    @classmethod
    def run_task(cls, task_id):
        """Dispatch a periodic task to the queue immediately, ignoring its schedule.

        Returns the dispatched celery task id, or None if the periodic task is missing.
        """
        from celery_service.celery_service import celery_app  # lazy: avoid import cycle

        task = get_periodic_task_by_id(task_id=task_id)
        if not task:
            return None
        async_result = celery_app.send_task(
            task.task,
            args=json.loads(task.args or "[]"),
            kwargs=json.loads(task.kwargs or "{}"),
            queue=task.queue or None,
        )
        return async_result.id

    @classmethod
    def get_task_from_id(cls, task_id):
        """
        Get CeleryTask obj from db
        :param task_id:
        :return:
        """
        task = get_periodic_task_by_id(task_id=task_id)

        if not task:
            return None
        return cls.from_db_data(task)

    @staticmethod
    def task_list(data: Dict) -> dict:
        """
        Get list of periodic celery tasks.
        :param data:
        :return:
        """
        tasks, total_count = get_periodic_tasks_from_filters(
            name=data.get('name'),
            enabled=data.get('enabled'),
            limit=data.get('limit'),
            offset=data.get('offset')
        )

        tasks = [CeleryTask.from_db_data(task) for task in tasks]
        tasks_data = [task.to_dict() for task in tasks]
        return get_list_with_pagination(tasks_data, data.get('limit'), data.get('offset'), total_count)

    @classmethod
    def from_db_data(cls, data: PeriodicTask):
        crontab = None
        if data.crontab:
            crontab = {
                "minute": data.crontab.minute,
                "hour": data.crontab.hour,
                "day_of_week": data.crontab.day_of_week,
                "day_of_month": data.crontab.day_of_month,
                "month_of_year": data.crontab.month_of_year,
                "timezone": data.crontab.timezone,
            }
        interval = None
        if data.interval:
            interval = {
                "every": data.interval.every,
                "period": data.interval.period,
            }
        return cls(
            task_id=data.id,
            name=data.name,
            task=data.task,
            crontab=crontab,
            interval=interval,
            args=json.loads(data.args or "[]"),
            kwargs=json.loads(data.kwargs or "{}"),
            queue=data.queue,
            enabled=data.enabled,
            one_off=data.one_off,
            expires=data.expires.isoformat() if data.expires else None,
            last_run_at=data.last_run_at.isoformat() if data.last_run_at else None,
            total_run_count=data.total_run_count,
            description=data.description,
        )

    def to_dict(self):
        return {
            "id": self.task_id,
            "object": "celery.task",
            "name": self.name,
            "task": self.task,
            "crontab": self.crontab,
            "interval": self.interval,
            "args": self.args,
            "kwargs": self.kwargs,
            "queue": self.queue,
            "enabled": self.enabled,
            "one_off": self.one_off,
            "expires": self.expires,
            "last_run_at": self.last_run_at,
            "total_run_count": self.total_run_count,
            "description": self.description
        }

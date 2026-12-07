import json
from typing import Dict

from celery_sqlalchemy_scheduler.models import PeriodicTask, CrontabSchedule, IntervalSchedule
from sqlalchemy.orm import joinedload

from sql_services.models import Session


def _get_or_create_crontab(session, crontab_data: Dict) -> CrontabSchedule:
    """Find existing crontab schedule or create a new one.

    Args:
        session: Open SQLAlchemy session
        crontab_data: Dict with minute, hour, day_of_week, day_of_month, month_of_year, timezone
    """
    schedule = session.query(CrontabSchedule).filter_by(**crontab_data).first()
    if not schedule:
        schedule = CrontabSchedule(**crontab_data)
        session.add(schedule)
        session.flush()
    return schedule


def _get_or_create_interval(session, interval_data: Dict) -> IntervalSchedule:
    """Find existing interval schedule or create a new one.

    Args:
        session: Open SQLAlchemy session
        interval_data: Dict with every, period
    """
    schedule = session.query(IntervalSchedule).filter_by(**interval_data).first()
    if not schedule:
        schedule = IntervalSchedule(**interval_data)
        session.add(schedule)
        session.flush()
    return schedule


def add_periodic_task(task_data: Dict) -> int:
    """Add periodic celery task to scheduler database.

    Args:
        task_data: Dict with task fields and crontab or interval schedule

    Returns:
        Id of the created PeriodicTask
    """
    with Session() as session:
        try:
            task = PeriodicTask(
                name=task_data["name"],
                task=task_data["task"],
                args=json.dumps(task_data.get("args", [])),
                kwargs=json.dumps(task_data.get("kwargs", {})),
                queue=task_data.get("queue"),
                enabled=task_data.get("enabled", True),
                one_off=task_data.get("one_off", False),
                expires=task_data.get("expires"),
                description=task_data.get("description", ""),
            )
            if task_data.get("crontab"):
                task.crontab_id = _get_or_create_crontab(session, task_data["crontab"]).id
            if task_data.get("interval"):
                task.interval_id = _get_or_create_interval(session, task_data["interval"]).id
            session.add(task)
            session.commit()
            return task.id
        except Exception as e:
            session.rollback()
            raise e


def get_periodic_tasks_from_filters(name=None, enabled=None, limit=None, offset=None):
    """Get list of periodic celery tasks.

    Args:
        name: Filter by task name (partial match)
        enabled: Filter by enabled flag
        limit: Maximum number of tasks to return
        offset: Number of records to skip

    Returns:
        Tuple with list of PeriodicTask objects and total count
    """
    with Session() as session:
        query = session.query(PeriodicTask).options(
            joinedload(PeriodicTask.crontab),
            joinedload(PeriodicTask.interval),
        )

        if name:
            query = query.filter(PeriodicTask.name.like(f"%{name}%"))
        if enabled is not None:
            query = query.filter_by(enabled=enabled)

        total_count = query.count()

        if offset:
            query = query.offset(int(offset))
        if limit:
            query = query.limit(int(limit))

        return query.all(), total_count


def get_periodic_task_by_id(task_id) -> PeriodicTask | None:
    """Get periodic task by id.

    Args:
        task_id: PeriodicTask id to search for

    Returns:
        PeriodicTask object or None if not found
    """
    with Session() as session:
        query = session.query(PeriodicTask).options(
            joinedload(PeriodicTask.crontab),
            joinedload(PeriodicTask.interval),
        ).filter_by(id=int(task_id))

        return query.first()


def get_periodic_task_by_name(name: str) -> PeriodicTask | None:
    """Get periodic task by uniq name.

    Args:
        name: PeriodicTask name to search for

    Returns:
        PeriodicTask object or None if not found
    """
    with Session() as session:
        return session.query(PeriodicTask).filter_by(name=str(name)).first()


def update_periodic_task(task_id, update_data: Dict):
    """Update periodic task in scheduler database.

    Uses instance-level update (not bulk query.update) so that the
    PeriodicTaskChanged ORM events fire and celery beat reloads the schedule.

    Args:
        task_id: PeriodicTask id to update
        update_data: Dictionary of fields to update
    """
    with Session() as session:
        try:
            task = session.query(PeriodicTask).filter_by(id=int(task_id)).first()

            crontab_data = update_data.pop("crontab", None)
            interval_data = update_data.pop("interval", None)
            if crontab_data:
                update_data["crontab_id"] = _get_or_create_crontab(session, crontab_data).id
                update_data["interval_id"] = None
            if interval_data:
                update_data["interval_id"] = _get_or_create_interval(session, interval_data).id
                update_data["crontab_id"] = None

            if "args" in update_data.keys():
                update_data["args"] = json.dumps(update_data["args"])
            if "kwargs" in update_data.keys():
                update_data["kwargs"] = json.dumps(update_data["kwargs"])

            task.update(**update_data)
            session.commit()
        except Exception as e:
            session.rollback()
            raise e


def delete_periodic_task(task_id) -> bool:
    """Delete periodic task from scheduler database.

    Args:
        task_id: PeriodicTask id to delete
    """
    with Session() as session:
        try:
            task = session.query(PeriodicTask).filter_by(id=int(task_id)).first()
            if not task:
                return False
            session.delete(task)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            raise e

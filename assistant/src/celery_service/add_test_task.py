import json

import pytz
from celery.schedules import crontab
from celery_sqlalchemy_scheduler.models import PeriodicTask, CrontabSchedule
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from sql_services.models import MYSQL_URI

engine = create_engine(MYSQL_URI)
Session = sessionmaker(bind=engine)
session = Session()

# Create a crontab schedule with pytz timezone
schedule_obj = crontab(
    minute='0',
    hour='6',
    day_of_week='mon-fri'
)
# Manually set timezone to pytz before converting
schedule_obj.tz = pytz.timezone("Europe/Kyiv")

schedule = CrontabSchedule.from_schedule(
    session,
    schedule_obj
)

# assistant_text =


task_kwargs = {
    "assistant_id": "logbook_mup_comment_analyze",
    "messages": [
        "Проанализируй коментарии студентов по всем филиям."
    ]
}

task = PeriodicTask(
    name='Analzyze assistant task',
    task='celery_service.tasks.trigger_logbook_analyze',
    crontab=schedule,
    enabled=True,
    kwargs=json.dumps(task_kwargs)
)

session.add(task)
session.commit()

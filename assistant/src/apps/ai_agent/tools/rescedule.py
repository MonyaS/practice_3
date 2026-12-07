import json
from typing import Annotated

import pytz
from celery_sqlalchemy_scheduler.models import PeriodicTask, CrontabSchedule
from itstep_logger import get_logger
from langchain.tools import tool
from langchain_core.tools.base import InjectedToolArg
from pydantic import BaseModel, Field

from apps.ai_agent.tools.utils import crontab_from_string
from sql_services.models import Session

log = get_logger()


class ReScheduleExecute(BaseModel):
    """
    Input for weather queries.
    """
    messages: str = Field(
        ...,
        description=(
            "Mandatory directive for the sub-agent. "
            "Formulate this as a direct command (e.g., 'Analyze...', 'Calculate...') "
            "that the sub-agent must execute immediately."
        )
    )
    # crontab_string: str = Field(
    #     ...,
    #     description="Crontab schedule that  (e.g., '*/5 * * * *' for every 5 minutes)"
    # )
    # run_immediately: bool = Field(
    #     default=False,
    #     description="Whether to run the task immediately without scheduling."
    # )


def build_reschedule_tool(assistant_id: str):
    @tool(args_schema=ReScheduleExecute,
          description="Function for creating sub agents, with same system prompt and some custom user one."
          )
    def create_sub_agent(
            messages: str,
            # crontab_string: str | None = "",
            # run_immediately: bool = False
    ) -> str:
        return reschedule_execute(
            assistant_id=assistant_id,
            messages=messages,
            # crontab_string=crontab_string,
            # run_immediately=run_immediately
        )

    return create_sub_agent


def reschedule_execute(
        assistant_id: Annotated[str, InjectedToolArg],
        messages: str,
        # crontab_string: str | None = "",
        # run_immediately: bool = False
) -> str:
    task_kwargs = {
        "assistant_id": assistant_id,
        "messages": [messages]
    }

    log.info(f"Execute task with: {task_kwargs}")
    from celery_service.tasks import trigger_logbook_analyze
    trigger_logbook_analyze.apply_async(kwargs=task_kwargs)
    return "Task executed immediately."

    session = Session()
    # Create a crontab schedule with pytz timezone
    schedule_obj = crontab_from_string(crontab_string)
    # Manually set timezone to pytz before converting
    schedule_obj.tz = pytz.timezone("Europe/Kyiv")

    schedule = CrontabSchedule.from_schedule(
        session,
        schedule_obj
    )

    task = PeriodicTask(
        name='Analzyze assistant task',
        task='celery_service.tasks.trigger_logbook_analyze',
        crontab=schedule,
        enabled=True,
        kwargs=json.dumps(task_kwargs)
    )

    session.add(task)
    session.commit()
    return "Reschedule task created successfully."

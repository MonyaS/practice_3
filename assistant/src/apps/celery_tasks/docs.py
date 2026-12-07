from marshmallow import Schema, fields, validate, EXCLUDE

from apps.general.general_docs import ListModelRequest, ListResponseSchema


class CrontabScheduleSchema(Schema):
    minute = fields.Str(required=False, load_default="*", metadata={
        "description": "Cron minute expression."
    })
    hour = fields.Str(required=False, load_default="*", metadata={
        "description": "Cron hour expression."
    })
    day_of_week = fields.Str(required=False, load_default="*", metadata={
        "description": "Cron day of week expression."
    })
    day_of_month = fields.Str(required=False, load_default="*", metadata={
        "description": "Cron day of month expression."
    })
    month_of_year = fields.Str(required=False, load_default="*", metadata={
        "description": "Cron month of year expression."
    })
    timezone = fields.Str(required=False, load_default="UTC", metadata={
        "description": "Timezone name for the crontab schedule (e.g. Europe/Kyiv)."
    })

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class IntervalScheduleSchema(Schema):
    every = fields.Int(required=True, validate=validate.Range(min=1), metadata={
        "description": "Run the task every N periods."
    })
    period = fields.Str(
        required=False,
        load_default="seconds",
        validate=validate.OneOf(["days", "hours", "minutes", "seconds", "microseconds"]),
        metadata={
            "description": "Period type for the interval schedule."
        }
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class CeleryTaskSchema(Schema):
    name = fields.Str(required=True, metadata={
        "description": "Uniq human-readable name of the periodic task."
    })
    task = fields.Str(required=True, metadata={
        "description": "Registered celery task path (e.g. celery_service.tasks.trigger_logbook_analyze)."
    })
    crontab = fields.Nested(CrontabScheduleSchema, required=False, allow_none=True, metadata={
        "description": "Crontab schedule. Exactly one of 'crontab' or 'interval' must be provided."
    })
    interval = fields.Nested(IntervalScheduleSchema, required=False, allow_none=True, metadata={
        "description": "Interval schedule. Exactly one of 'crontab' or 'interval' must be provided."
    })
    args = fields.List(fields.Raw(), required=False, load_default=[], metadata={
        "description": "Positional arguments for the celery task."
    })
    kwargs = fields.Dict(required=False, load_default={}, metadata={
        "description": "Keyword arguments for the celery task."
    })
    queue = fields.Str(required=False, allow_none=True, metadata={
        "description": "Celery queue name."
    })
    enabled = fields.Bool(required=False, load_default=True, metadata={
        "description": "Whether the task is enabled for scheduling."
    })
    one_off = fields.Bool(required=False, load_default=False, metadata={
        "description": "Run the task only once and then disable it."
    })
    expires = fields.DateTime(required=False, allow_none=True, load_default=None, metadata={
        "description": "Absolute datetime (ISO 8601) after which the task stops being scheduled. "
                       "Leave null for recurring tasks — a past value makes beat publish with TTL=0."
    })
    description = fields.Str(required=False, load_default="", metadata={
        "description": "Task description."
    })

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ModifyCeleryTaskRequest(Schema):
    name = fields.Str(required=False, metadata={
        "description": "Uniq human-readable name of the periodic task."
    })
    task = fields.Str(required=False, metadata={
        "description": "Registered celery task path."
    })
    crontab = fields.Nested(CrontabScheduleSchema, required=False, allow_none=True, metadata={
        "description": "New crontab schedule. Replaces existing schedule."
    })
    interval = fields.Nested(IntervalScheduleSchema, required=False, allow_none=True, metadata={
        "description": "New interval schedule. Replaces existing schedule."
    })
    args = fields.List(fields.Raw(), required=False, metadata={
        "description": "Positional arguments for the celery task."
    })
    kwargs = fields.Dict(required=False, metadata={
        "description": "Keyword arguments for the celery task."
    })
    queue = fields.Str(required=False, allow_none=True, metadata={
        "description": "Celery queue name."
    })
    enabled = fields.Bool(required=False, metadata={
        "description": "Whether the task is enabled for scheduling."
    })
    one_off = fields.Bool(required=False, metadata={
        "description": "Run the task only once and then disable it."
    })
    expires = fields.DateTime(required=False, allow_none=True, metadata={
        "description": "Absolute datetime (ISO 8601) after which the task stops being scheduled. "
                       "Send null to clear a stale expiration; omit to leave unchanged."
    })
    description = fields.Str(required=False, metadata={
        "description": "Task description."
    })

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class CeleryTaskSchemaListItem(Schema):
    id = fields.Int(required=True, metadata={
        "description": "Uniq id of the periodic task."
    })
    object = fields.Str(required=True, metadata={
        "description": "Object type, always 'celery.task'."
    })
    name = fields.Str(required=True, metadata={
        "description": "Uniq human-readable name of the periodic task."
    })
    task = fields.Str(required=True, metadata={
        "description": "Registered celery task path."
    })
    crontab = fields.Nested(CrontabScheduleSchema, required=False, allow_none=True, metadata={
        "description": "Crontab schedule if set."
    })
    interval = fields.Nested(IntervalScheduleSchema, required=False, allow_none=True, metadata={
        "description": "Interval schedule if set."
    })
    args = fields.List(fields.Raw(), required=True, metadata={
        "description": "Positional arguments for the celery task."
    })
    kwargs = fields.Dict(required=True, metadata={
        "description": "Keyword arguments for the celery task."
    })
    queue = fields.Str(required=False, allow_none=True, metadata={
        "description": "Celery queue name."
    })
    enabled = fields.Bool(required=True, metadata={
        "description": "Whether the task is enabled for scheduling."
    })
    one_off = fields.Bool(required=True, metadata={
        "description": "Run the task only once and then disable it."
    })
    expires = fields.Str(required=False, allow_none=True, metadata={
        "description": "Absolute datetime (ISO 8601) after which the task stops being scheduled, if set."
    })
    last_run_at = fields.Str(required=False, allow_none=True, metadata={
        "description": "Datetime of the last task run."
    })
    total_run_count = fields.Int(required=True, metadata={
        "description": "Total number of times the task has been run."
    })
    description = fields.Str(required=False, metadata={
        "description": "Task description."
    })


class ListCeleryTasksSchema(ListModelRequest):
    name = fields.Str(
        required=False,
        allow_none=True,
        metadata={
            "description": "Filter tasks by name (partial match)."
        }
    )
    enabled = fields.Bool(
        required=False,
        allow_none=True,
        metadata={
            "description": "Filter tasks by enabled flag."
        }
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class CeleryTasksListSchema(ListResponseSchema):
    """List of celery periodic tasks with pagination."""
    data = fields.List(fields.Nested(CeleryTaskSchemaListItem), required=True)

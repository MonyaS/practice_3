from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.orm import joinedload

from sql_services.models import RunModel, Session

if TYPE_CHECKING:
    from apps.runs.run_class import Run


def add_run(run: Run):
    """Store run in database.

    Args:
        run: Run object to store
    """

    with Session() as session:
        try:
            message = RunModel(
                run_id=run.run_id,
                thread_id=run.thread.thread_id,
                assistant_id=run.assistant.assistant_id,
                status=run.status,
                created_at=run.created_at,
                started_at=run.started_at,
                expires_at=run.expires_at,
                cancelled_at=run.cancelled_at,
                failed_at=run.failed_at,
                completed_at=run.completed_at,
                last_error=run.last_error,
                model=run.model,
                instructions=run.instructions,
                language=run.language,
                tools=run.tools,
                meta=run.metadata,
                usage=run.usage,
                stream=run.stream,
                reasoning_effort=run.reasoning_effort,
                temperature=run.temperature,
                top_p=run.top_p,
                max_prompt_tokens=run.max_prompt_tokens,
                max_completion_tokens=run.max_completion_tokens,
                truncation_strategy=run.truncation_strategy,
                response_format=run.response_format,
                tool_choice=run.tool_choice,
                parallel_tool_calls=run.parallel_tool_calls,
            )
            session.add(message)

            session.commit()
        except Exception:
            session.rollback()
            raise


def get_runs_from_filters(
    thread_id, after=None, before=None, limit=None, offset=None, order=None, run_id=None
) -> tuple[list[RunModel], int] | RunModel:
    """Get all messages for thread with optional filters.

    Args:
        thread_id: Thread ID to search for
        after: Message ID to get messages after
        before: Message ID to get messages before
        limit: Maximum number of messages to return
        offset: Number for records to skip
        order: Sort order ('asc' or 'desc')
        run_id: Run ID to filter messages by
    Returns:
        Tuple with list of RunModel objects and total count, or single RunModel if run_id provided
    """

    with Session() as session:
        # Eager-load thread/assistant so they're available after the session
        # closes — otherwise Run.from_db_data() triggers a lazy load on a
        # detached instance and raises DetachedInstanceError.
        query = (
            session.query(RunModel)
            .options(
                joinedload(RunModel.thread),
                joinedload(RunModel.assistant),
            )
            .filter_by(thread_id=str(thread_id))
        )

        if run_id:
            query = query.filter_by(run_id=str(run_id))
            return query.first()

        if after:
            query = query.filter(RunModel.created_at > str(after))
        if before:
            query = query.filter(RunModel.created_at < str(before))

        if order == "desc":
            query = query.order_by(RunModel.created_at.desc())
        else:
            query = query.order_by(RunModel.created_at.asc())

        total_count = query.count()

        if offset:
            query = query.offset(int(offset))
        if limit:
            query = query.limit(int(limit))

        return query.all(), total_count


def update_run(thread_id: str, run_id: str, update_data: dict):
    """Update run in database.

    Args:
        thread_id: Thread ID
        run_id: Run ID to update
        update_data: Dictionary of fields to update
    """
    with Session() as session:
        try:
            if "metadata" in update_data:
                update_data["meta"] = update_data.pop("metadata")
            session.query(RunModel).filter_by(
                thread_id=thread_id, run_id=run_id
            ).update(update_data)
            session.commit()
        except Exception:
            session.rollback()
            raise


def claim_run_for_resume(thread_id: str, run_id: str) -> bool:
    """Atomically move a run from requires_action to in_progress. False if somebody else already did."""
    with Session() as session:
        try:
            claimed = (
                session.query(RunModel)
                .filter_by(thread_id=thread_id, run_id=run_id, status="requires_action")
                .update({"status": "in_progress"})
            )
            session.commit()
            return claimed == 1
        except Exception:
            session.rollback()
            raise


def get_assistant_run_stats(assistant_id: str, days: int = 7) -> dict:
    """Aggregate run statistics for one assistant over the last `days` days.

    Args:
        assistant_id: Assistant ID
        days: Window size in days
    Returns:
        Dict with totals, per-day, per-hour (last 24h) counts and peak minute.
    """
    import time

    from sqlalchemy import func

    now = int(time.time())
    since = now - days * 86400
    day_expr = func.date_format(func.from_unixtime(RunModel.created_at), "%Y-%m-%d")
    hour_expr = func.date_format(
        func.from_unixtime(RunModel.created_at), "%Y-%m-%d %H:00"
    )
    minute_expr = func.date_format(
        func.from_unixtime(RunModel.created_at), "%Y-%m-%d %H:%i"
    )

    with Session() as session:
        window = [RunModel.assistant_id == assistant_id, RunModel.created_at >= since]

        total_runs = (
            session.query(func.count(RunModel.run_id)).filter(*window).scalar() or 0
        )
        total_threads = (
            session.query(func.count(func.distinct(RunModel.thread_id)))
            .filter(*window)
            .scalar()
            or 0
        )

        per_day = (
            session.query(day_expr, func.count(RunModel.run_id))
            .filter(*window)
            .group_by(day_expr)
            .order_by(day_expr)
            .all()
        )

        per_hour = (
            session.query(hour_expr, func.count(RunModel.run_id))
            .filter(
                RunModel.assistant_id == assistant_id,
                RunModel.created_at >= now - 86400,
            )
            .group_by(hour_expr)
            .order_by(hour_expr)
            .all()
        )

        peak = (
            session.query(minute_expr, func.count(RunModel.run_id).label("c"))
            .filter(*window)
            .group_by(minute_expr)
            .order_by(func.count(RunModel.run_id).desc())
            .first()
        )

        active_minutes = (
            session.query(func.count(func.distinct(minute_expr)))
            .filter(*window)
            .scalar()
            or 0
        )

        active_hours = (
            session.query(func.count(func.distinct(hour_expr))).filter(*window).scalar()
            or 0
        )

        peak_hour = (
            session.query(hour_expr, func.count(RunModel.run_id).label("c"))
            .filter(*window)
            .group_by(hour_expr)
            .order_by(func.count(RunModel.run_id).desc())
            .first()
        )

        hod_expr = func.hour(func.from_unixtime(RunModel.created_at))
        per_hod = dict(
            session.query(hod_expr, func.count(RunModel.run_id))
            .filter(*window)
            .group_by(hod_expr)
            .all()
        )

    return {
        "object": "assistant.stats",
        "days": days,
        "total_runs": int(total_runs),
        "total_threads": int(total_threads),
        "per_day": [{"date": d, "count": int(c)} for d, c in per_day],
        "per_hour": [{"hour": h, "count": int(c)} for h, c in per_hour],
        "per_hour_of_day": [
            {"hour": h, "count": int(per_hod.get(h, 0))} for h in range(24)
        ],
        "peak_minute": {"minute": peak[0], "count": int(peak[1])} if peak else None,
        "avg_per_minute": round(int(total_runs) / int(active_minutes), 2)
        if active_minutes
        else 0,
        "avg_per_hour": round(int(total_runs) / int(active_hours), 2)
        if active_hours
        else 0,
        "peak_hour": {"hour": peak_hour[0], "count": int(peak_hour[1])}
        if peak_hour
        else None,
    }

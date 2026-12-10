from __future__ import annotations

import time
from typing import TYPE_CHECKING

from sqlalchemy import func, select, update
from sqlalchemy.orm import joinedload

from sql_services.models import RunModel, Session
from sql_services.pagination import fetch_page

if TYPE_CHECKING:
    from apps.runs.run_class import Run


async def add_run(run: Run) -> None:
    """Store run in database.

    Args:
        run: Run object to store
    """
    async with Session() as session:
        try:
            session.add(
                RunModel(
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
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_runs_from_filters(
    thread_id, after=None, before=None, limit=None, offset=None, order=None, run_id=None
) -> tuple[list[RunModel], int] | RunModel | None:
    """Get all runs for thread with optional filters.

    Args:
        thread_id: Thread ID to search for
        after: Run created_at to get runs after
        before: Run created_at to get runs before
        limit: Maximum number of runs to return
        offset: Number for records to skip
        order: Sort order ('asc' or 'desc')
        run_id: Run ID to filter runs by
    Returns:
        Tuple with list of RunModel objects and total count, or single RunModel if run_id provided
    """
    async with Session() as session:
        # Eager-load thread/assistant so they're available after the session
        # closes: a lazy load on a detached instance is impossible (and in async never allowed).
        query = (
            select(RunModel)
            .options(
                joinedload(RunModel.thread),
                joinedload(RunModel.assistant),
            )
            .where(RunModel.thread_id == str(thread_id))
        )

        if run_id:
            result = await session.execute(query.where(RunModel.run_id == str(run_id)))
            return result.unique().scalars().first()

        if after:
            query = query.where(RunModel.created_at > str(after))
        if before:
            query = query.where(RunModel.created_at < str(before))

        if order == "desc":
            query = query.order_by(RunModel.created_at.desc())
        else:
            query = query.order_by(RunModel.created_at.asc())

        return await fetch_page(session, query, offset, limit)


async def delete_run(thread_id: str, run_id: str) -> bool:
    async with Session() as session:
        try:
            row = await session.scalar(
                select(RunModel).where(
                    RunModel.thread_id == thread_id, RunModel.run_id == run_id
                )
            )
            if not row:
                return False
            await session.delete(row)
            await session.commit()
            return True
        except Exception:
            await session.rollback()
            raise


async def update_run(thread_id: str, run_id: str, update_data: dict) -> None:
    """Update run in database.

    Args:
        thread_id: Thread ID
        run_id: Run ID to update
        update_data: Dictionary of fields to update
    """
    async with Session() as session:
        try:
            if "metadata" in update_data:
                update_data["meta"] = update_data.pop("metadata")
            await session.execute(
                update(RunModel)
                .where(RunModel.thread_id == thread_id, RunModel.run_id == run_id)
                .values(**update_data)
                .execution_options(synchronize_session=False)
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def claim_run_for_resume(thread_id: str, run_id: str) -> bool:
    """Atomically move a run from requires_action to in_progress. False if somebody else already did."""
    async with Session() as session:
        try:
            result = await session.execute(
                update(RunModel)
                .where(
                    RunModel.thread_id == thread_id,
                    RunModel.run_id == run_id,
                    RunModel.status == "requires_action",
                )
                .values(status="in_progress")
                .execution_options(synchronize_session=False)
            )
            await session.commit()
            return result.rowcount == 1
        except Exception:
            await session.rollback()
            raise


async def get_assistant_run_stats(assistant_id: str, days: int = 7) -> dict:
    """Aggregate run statistics for one assistant over the last `days` days.

    Args:
        assistant_id: Assistant ID
        days: Window size in days
    Returns:
        Dict with totals, per-day, per-hour (last 24h) counts and peak minute.
    """
    now = int(time.time())
    since = now - days * 86400
    day_expr = func.date_format(func.from_unixtime(RunModel.created_at), "%Y-%m-%d")
    hour_expr = func.date_format(
        func.from_unixtime(RunModel.created_at), "%Y-%m-%d %H:00"
    )
    minute_expr = func.date_format(
        func.from_unixtime(RunModel.created_at), "%Y-%m-%d %H:%i"
    )
    hod_expr = func.hour(func.from_unixtime(RunModel.created_at))
    runs_count = func.count(RunModel.run_id)

    async with Session() as session:
        window = [RunModel.assistant_id == assistant_id, RunModel.created_at >= since]

        total_runs = await session.scalar(select(runs_count).where(*window)) or 0
        total_threads = (
            await session.scalar(
                select(func.count(func.distinct(RunModel.thread_id))).where(*window)
            )
            or 0
        )

        per_day = (
            await session.execute(
                select(day_expr, runs_count)
                .where(*window)
                .group_by(day_expr)
                .order_by(day_expr)
            )
        ).all()

        per_hour = (
            await session.execute(
                select(hour_expr, runs_count)
                .where(
                    RunModel.assistant_id == assistant_id,
                    RunModel.created_at >= now - 86400,
                )
                .group_by(hour_expr)
                .order_by(hour_expr)
            )
        ).all()

        peak = (
            await session.execute(
                select(minute_expr, runs_count.label("c"))
                .where(*window)
                .group_by(minute_expr)
                .order_by(runs_count.desc())
            )
        ).first()

        active_minutes = (
            await session.scalar(
                select(func.count(func.distinct(minute_expr))).where(*window)
            )
            or 0
        )

        active_hours = (
            await session.scalar(
                select(func.count(func.distinct(hour_expr))).where(*window)
            )
            or 0
        )

        peak_hour = (
            await session.execute(
                select(hour_expr, runs_count.label("c"))
                .where(*window)
                .group_by(hour_expr)
                .order_by(runs_count.desc())
            )
        ).first()

        per_hod = dict(
            (
                await session.execute(
                    select(hod_expr, runs_count).where(*window).group_by(hod_expr)
                )
            ).all()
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

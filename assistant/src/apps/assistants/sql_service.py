from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import or_, select, update
from sqlalchemy.orm import joinedload

from sql_services.models import AssistantModel, Session
from sql_services.pagination import fetch_page

if TYPE_CHECKING:
    from apps.assistants.assistant_class import Assistant


def by_id_or_alias(assistant_id: str):
    return or_(
        AssistantModel.assistant_id == assistant_id,
        AssistantModel.alias == assistant_id,
    )


async def add_assistant(assistant: Assistant) -> None:
    """Store assistant in the database.

    Args:
        assistant: Assistant object to store
    """
    async with Session() as session:
        try:
            session.add(
                AssistantModel(
                    assistant_id=assistant.assistant_id,
                    alias=assistant.alias,
                    name=assistant.name,
                    created_at=assistant.created_at,
                    description=assistant.description,
                    provider=assistant.provider,
                    model=assistant.model,
                    tools=assistant.tools,
                    meta=assistant.metadata,
                    top_p=assistant.top_p,
                    temperature=assistant.temperature,
                    max_completion_tokens=assistant.max_completion_tokens,
                    rate_limit_per_min=assistant.rate_limit_per_min,
                    daily_budget_usd=assistant.daily_budget_usd,
                    response_format=assistant.response_format,
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def delete_assistant(assistant_id: str) -> bool:
    """Delete assistant from database.

    Args:
        assistant_id: Assistant ID to delete
    """
    async with Session() as session:
        try:
            assistant = await session.scalar(
                select(AssistantModel).where(
                    AssistantModel.assistant_id == assistant_id
                )
            )
            if not assistant:
                return False
            await session.delete(assistant)
            await session.commit()
            return True
        except Exception:
            await session.rollback()
            raise


async def get_assistants_from_filter(
    assistant_id=None,
    after=None,
    before=None,
    limit=None,
    offset=None,
    order=None,
    search=None,
) -> tuple[list[AssistantModel], int] | AssistantModel | None:
    """Retrieve assistants with optional filters.

    Args:
        assistant_id: Assistant ID (or alias) to search for specific assistant
        after: Cursor for pagination - get assistants after this timestamp
        before: Cursor for pagination - get assistants before this timestamp
        limit: Maximum number of assistants to return
        offset: Number for records to skip
        order: Sort order ('asc' or 'desc')

    Returns:
        Single AssistantModel if assistant_id provided, otherwise (list of AssistantModel objects, total)
    """
    async with Session() as session:
        query = select(AssistantModel).options(joinedload(AssistantModel.prompts))
        if assistant_id:
            result = await session.execute(
                query.where(by_id_or_alias(str(assistant_id)))
            )
            return result.unique().scalars().first()

        if search:
            pattern = f"%{search}%"
            query = query.where(
                or_(
                    AssistantModel.name.ilike(pattern),
                    AssistantModel.alias.ilike(pattern),
                    AssistantModel.assistant_id.ilike(pattern),
                )
            )
        if after:
            query = query.where(AssistantModel.created_at > str(after))
        if before:
            query = query.where(AssistantModel.created_at < str(before))

        if order == "desc":
            query = query.order_by(AssistantModel.created_at.desc())
        else:
            query = query.order_by(AssistantModel.created_at.asc())

        return await fetch_page(session, query, offset, limit)


async def update_assistant(assistant_id: str, update_data: dict) -> None:
    """Update assistant in database.

    Args:
        assistant_id: Assistant ID or alias to update
        update_data: Dictionary of fields to update
    """
    async with Session() as session:
        try:
            if "metadata" in update_data:
                update_data["meta"] = update_data.pop("metadata")
            await session.execute(
                update(AssistantModel)
                .where(by_id_or_alias(assistant_id))
                .values(**update_data)
                .execution_options(synchronize_session=False)
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise

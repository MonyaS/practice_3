from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import delete, select, update

from sql_services.models import PromptModel, PromptVariableModel, Session
from sql_services.pagination import fetch_page

if TYPE_CHECKING:
    from apps.assistants.assistant_class import Assistant
    from apps.prompts.prompt_class import Prompt


async def get_prompt_variables() -> dict:
    """Global prompt formatting defaults as {name: value}."""
    async with Session() as session:
        result = await session.execute(select(PromptVariableModel))
        return {v.name: v.value for v in result.scalars().all()}


async def list_prompt_variables() -> list[dict]:
    async with Session() as session:
        result = await session.execute(select(PromptVariableModel))
        return [v.to_dict() for v in result.scalars().all()]


async def upsert_prompt_variable(name: str, value: str) -> dict:
    async with Session() as session:
        try:
            variable = await session.scalar(
                select(PromptVariableModel).where(PromptVariableModel.name == name)
            )
            if variable:
                variable.value = value
            else:
                variable = PromptVariableModel(name=name, value=value)
                session.add(variable)
            await session.commit()
            return variable.to_dict()
        except Exception:
            await session.rollback()
            raise


async def delete_prompt_variable(name: str) -> bool:
    async with Session() as session:
        try:
            result = await session.execute(
                delete(PromptVariableModel)
                .where(PromptVariableModel.name == name)
                .execution_options(synchronize_session=False)
            )
            await session.commit()
            return bool(result.rowcount)
        except Exception:
            await session.rollback()
            raise


async def add_prompt(assistant: Assistant, prompt: Prompt) -> None:
    """Add prompt for assistant.

    Args:
        assistant: Assistant object
        prompt: Document object with metadata
    """
    async with Session() as session:
        try:
            session.add(
                PromptModel(
                    prompt_id=prompt.prompt_id,
                    assistant_id=assistant.assistant_id,
                    prompt=prompt.text,
                    language=prompt.language,
                    meta=prompt.metadata,
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_prompts_from_filters(
    assistant_id, language=None, limit=None, offset=None
) -> tuple[list[PromptModel], int] | PromptModel | None:
    """Get list of prompts for certain assistant.

    Args:
        language: language code for prompt
        assistant_id: Assistant ID to search for
        limit: Maximum number of prompts to return
        offset: Number for records to skip

    Returns:
        Single PromptModel if language provided, otherwise tuple with list of PromptModel objects and total count
    """
    async with Session() as session:
        query = select(PromptModel).where(PromptModel.assistant_id == str(assistant_id))

        if language:
            result = await session.execute(
                query.where(PromptModel.language == str(language))
            )
            return result.scalars().first()

        return await fetch_page(session, query, offset, limit)


async def get_prompt_by_id(prompt_id) -> PromptModel | None:
    """Get prompt by id, or None if not found."""
    async with Session() as session:
        return await session.scalar(
            select(PromptModel).where(PromptModel.prompt_id == str(prompt_id))
        )


async def update_prompt(assistant_id: str, prompt_id: str, update_data: dict) -> None:
    """Update prompt in database.

    Args:
        assistant_id: Assistant ID
        prompt_id: Prompt ID to update
        update_data: Dictionary of fields to update
    """
    async with Session() as session:
        try:
            if "metadata" in update_data:
                update_data["meta"] = update_data.pop("metadata")
            if "text" in update_data:
                update_data["prompt"] = update_data.pop("text")
            await session.execute(
                update(PromptModel)
                .where(PromptModel.prompt_id == prompt_id)
                .values(**update_data)
                .execution_options(synchronize_session=False)
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def delete_prompt(assistant_id: str, prompt_id: str) -> bool:
    """Delete prompt from database."""
    async with Session() as session:
        try:
            row = await session.scalar(
                select(PromptModel).where(
                    PromptModel.assistant_id == assistant_id,
                    PromptModel.prompt_id == prompt_id,
                )
            )
            await session.delete(row)
            await session.commit()
            return True
        except Exception:
            await session.rollback()
            raise

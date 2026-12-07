from __future__ import annotations

from typing import TYPE_CHECKING

from sql_services.models import PromptModel, PromptVariableModel, Session

if TYPE_CHECKING:
    from apps.assistants.assistant_class import Assistant
    from apps.prompts.prompt_class import Prompt


def get_prompt_variables() -> dict:
    """Global prompt formatting defaults as {name: value}."""
    with Session() as session:
        return {v.name: v.value for v in session.query(PromptVariableModel).all()}


def list_prompt_variables() -> list[dict]:
    with Session() as session:
        return [v.to_dict() for v in session.query(PromptVariableModel).all()]


def upsert_prompt_variable(name: str, value: str) -> dict:
    with Session() as session:
        try:
            variable = session.query(PromptVariableModel).filter_by(name=name).first()
            if variable:
                variable.value = value
            else:
                variable = PromptVariableModel(name=name, value=value)
                session.add(variable)
            session.commit()
            return variable.to_dict()
        except Exception:
            session.rollback()
            raise


def delete_prompt_variable(name: str) -> bool:
    with Session() as session:
        try:
            deleted = session.query(PromptVariableModel).filter_by(name=name).delete()
            session.commit()
            return bool(deleted)
        except Exception:
            session.rollback()
            raise


def add_prompt(assistant: Assistant, prompt: Prompt):
    """Add prompt for assistant.

    Args:
        assistant: Assistant object
        prompt: Document object with metadata
    """
    with Session() as session:
        try:
            vector_doc = PromptModel(
                prompt_id=prompt.prompt_id,
                assistant_id=assistant.assistant_id,
                prompt=prompt.text,
                language=prompt.language,
                meta=prompt.metadata,
            )
            session.add(vector_doc)
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_prompts_from_filters(assistant_id, language=None, limit=None, offset=None):
    """Get list of prompts for certain assistant.

    Args:
        language: language code for prompt
        assistant_id: Assistant ID to search for
        limit: Maximum number of prompts to return
        offset: Number for records to skip
        order: Sort order ('asc' or 'desc')

    Returns:
        Single PromptModel if language provided, otherwise tuple with list of PromptModel objects and total count
    """
    with Session() as session:
        query = session.query(PromptModel).filter_by(assistant_id=str(assistant_id))

        if language:
            query = query.filter_by(language=str(language))
            return query.first()

        total_count = query.count()

        if offset:
            query = query.offset(int(offset))
        if limit:
            query = query.limit(int(limit))

        return query.all(), total_count


def get_prompt_by_id(prompt_id) -> list[PromptModel] | PromptModel:
    """Get prompt for certain prompt.

    Args:
        prompt_id: Prompt ID to search for

    Returns:
        Thread object or None if not found
    """
    with Session() as session:
        query = session.query(PromptModel).filter_by(prompt_id=str(prompt_id))

        return query.first()


def update_prompt(assistant_id: str, prompt_id: str, update_data: dict):
    """Update prompt in database.

    Args:
        assistant_id: Assistant ID
        prompt_id: Prompt ID to update
        update_data: Dictionary of fields to update
    """
    with Session() as session:
        try:
            if "metadata" in update_data:
                update_data["meta"] = update_data.pop("metadata")
            if "text" in update_data:
                update_data["prompt"] = update_data.pop("text")
            session.query(PromptModel).filter_by(prompt_id=prompt_id).update(
                update_data
            )
            session.commit()
        except Exception:
            session.rollback()
            raise


def delete_prompt(assistant_id: str, prompt_id: str):
    """Delete prompt from database.

    Args:
        assistant_id: Thread ID
        prompt_id: Message ID to delete
    """
    with Session() as session:
        try:
            run = (
                session.query(PromptModel)
                .filter_by(assistant_id=assistant_id, prompt_id=prompt_id)
                .first()
            )
            session.delete(run)
            session.commit()
            return True
        except Exception:
            session.rollback()
            raise

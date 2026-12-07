from typing import Dict

from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from sql_services.models import Session, AssistantModel


def add_assistant(assistant: 'Assistant'):
    """Store assistant in MySQL database.

    Args:
        assistant: Assistant object to store
    """
    with Session() as session:
        try:
            # Store assistant in MySQL
            assistant = AssistantModel(
                assistant_id=assistant.assistant_id,
                alias=assistant.alias,
                assistant_type=assistant.assistant_type,
                parent_id=assistant.parent_id,
                name=assistant.name,
                created_at=assistant.created_at,
                description=assistant.description,
                provider=assistant.provider,
                model=assistant.model,
                # instructions=assistant.instructions,
                tools=assistant.tools,
                meta=assistant.metadata,
                milvus_collection=assistant.milvus_collection,
                top_p=assistant.top_p,
                temperature=assistant.temperature,
                max_completion_tokens=assistant.max_completion_tokens,
                response_format=assistant.response_format
            )
            session.add(assistant)
            session.commit()
        except Exception as e:
            session.rollback()
            raise e


def delete_assistant(assistant_id: str):
    """Delete assistant from database.

    Args:
        assistant_id: Assistant ID to delete
    """
    with Session() as session:
        try:
            assistant = session.query(AssistantModel).filter_by(assistant_id=assistant_id).first()
            if not assistant:
                return False
            session.delete(assistant)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            raise e


def get_assistants_from_filter(
        assistant_id=None,
        after=None,
        before=None,
        limit=None,
        offset=None,
        order=None,
        assistant_type=None,
        search=None,
) -> tuple[list[AssistantModel], int] | AssistantModel:
    """Retrieve assistants with optional filters.

    Args:
        assistant_id: Assistant ID to search for specific assistant
        after: Cursor for pagination - get assistants after this timestamp
        before: Cursor for pagination - get assistants before this timestamp
        limit: Maximum number of assistants to return
        offset: Number for records to skip
        order: Sort order ('asc' or 'desc')
        assistant_type: Filter assistants by type

    Returns:
        Single AssistantModel if assistant_id provided, otherwise list of AssistantModel objects
    """
    with Session() as session:
        query = session.query(AssistantModel).options(
            joinedload(AssistantModel.vector_documents),
            joinedload(AssistantModel.prompts),
            joinedload(AssistantModel.subagents)  # Add this line
        )
        if assistant_id:
            query = query.filter(
                or_(AssistantModel.assistant_id == str(assistant_id),
                    AssistantModel.alias == str(assistant_id))
            )
            return query.first()

        if assistant_type:
            query = query.filter(AssistantModel.assistant_type == str(assistant_type))
        if search:
            pattern = f"%{search}%"
            query = query.filter(or_(
                AssistantModel.name.ilike(pattern),
                AssistantModel.alias.ilike(pattern),
                AssistantModel.assistant_id.ilike(pattern),
            ))
        if after:
            query = query.filter(AssistantModel.created_at > str(after))
        if before:
            query = query.filter(AssistantModel.created_at < str(before))

        if order == 'desc':
            query = query.order_by(AssistantModel.created_at.desc())
        else:
            query = query.order_by(AssistantModel.created_at.asc())

        total_count = query.count()

        if offset:
            query = query.offset(int(offset))
        if limit:
            query = query.limit(int(limit))

        return query.all(), total_count


def update_assistant(assistant_id: str, update_data: Dict):
    """Update assistant in database.

    Args:
        assistant_id: Assistant ID or alias to update
        update_data: Dictionary of fields to update
    """
    with Session() as session:
        try:
            if "metadata" in update_data.keys():
                update_data["meta"] = update_data.pop("metadata")
            print(update_data)
            session.query(AssistantModel).filter(
                or_(AssistantModel.assistant_id == assistant_id,
                    AssistantModel.alias == assistant_id)
            ).update(update_data)
            session.commit()
        except Exception as e:
            session.rollback()
            raise e

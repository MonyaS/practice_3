from __future__ import annotations

import uuid
from typing import List, Optional

from apps.knowledge_base.models import KnowledgeBaseModel
from sql_services.db import Session


def create_knowledge_base(name: str, description: str | None, external_id: str | None) -> KnowledgeBaseModel:
    with Session() as session:
        try:
            knowledge_base = KnowledgeBaseModel(
                knowledge_base_id=str(uuid.uuid4()),
                name=name,
                description=description,
                external_id=external_id,
            )
            session.add(knowledge_base)
            session.commit()
            session.refresh(knowledge_base)
            return knowledge_base
        except Exception as e:
            session.rollback()
            raise e


def get_knowledge_base_by_name(name: str) -> Optional[KnowledgeBaseModel]:
    with Session() as session:
        return session.query(KnowledgeBaseModel).filter_by(name=name).first()


def list_knowledge_bases(external_id: str | None = None) -> List[KnowledgeBaseModel]:
    with Session() as session:
        query = session.query(KnowledgeBaseModel)
        if external_id:
            query = query.filter_by(external_id=external_id)
        return query.all()


def delete_knowledge_base(name: str) -> bool:
    with Session() as session:
        try:
            knowledge_base = session.query(KnowledgeBaseModel).filter_by(name=name).first()
            if not knowledge_base:
                return False
            session.delete(knowledge_base)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            raise e

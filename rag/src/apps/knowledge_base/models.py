from __future__ import annotations

import re
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Text
from sqlalchemy.orm import relationship

from sql_services.db import Base

KNOWLEDGE_BASE_NAME_PATTERN = r"^[a-z][a-z0-9_-]{0,63}$"
KNOWLEDGE_BASE_NAME_RE = re.compile(KNOWLEDGE_BASE_NAME_PATTERN)


class KnowledgeBaseModel(Base):
    __tablename__ = "knowledge_base"

    knowledge_base_id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    external_id = Column(String(100), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    documents = relationship(
        "DocumentModel", back_populates="knowledge_base", cascade="all, delete-orphan", passive_deletes=True
    )

    def to_dict(self) -> dict:
        return {
            "knowledge_base_id": self.knowledge_base_id,
            "name": self.name,
            "description": self.description,
            "external_id": self.external_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

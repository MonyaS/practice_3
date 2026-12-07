from __future__ import annotations

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

# Register KnowledgeBaseModel too: the DocumentModel.knowledge_base relationship references it by
# name, so it must be mapped whenever DocumentModel is used (e.g. by the ingest CLI,
# which otherwise never imports the knowledge_base app).
from apps.knowledge_base.models import KnowledgeBaseModel  # noqa: F401
from config import VECTOR_SIZE, VECTOR_TABLE_NAME
from sql_services.db import Base

# pending only exists inside a synchronous ingest call: the record is created, then done / failed.
STATUS_PENDING = "pending"
STATUS_DONE = "done"
STATUS_FAILED = "failed"


class DocumentModel(Base):
    __tablename__ = "documents"

    doc_id = Column(String(36), primary_key=True)
    knowledge_base_id = Column(
        String(36),
        ForeignKey("knowledge_base.knowledge_base_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    external_id = Column(String(100), nullable=True, index=True)
    source = Column(String(512), nullable=True)
    status = Column(String(20), nullable=False, default=STATUS_PENDING)
    error = Column(Text, nullable=True)
    chunks_count = Column(Integer, nullable=False, default=0)
    meta = Column("metadata", JSONB, nullable=True)
    # sha256 of the indexed text (title header included); NULL until the first successful ingest
    content_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    knowledge_base = relationship("KnowledgeBaseModel", back_populates="documents")

    def to_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "knowledge_base_id": self.knowledge_base_id,
            "external_id": self.external_id,
            "source": self.source,
            "status": self.status,
            "error": self.error,
            "chunks_count": self.chunks_count,
            "metadata": self.meta,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class DocumentChunkModel(Base):
    """Embedded document chunks, one row per chunk. Written and searched through langchain's
    PGVectorStore, so the id / content / embedding / langchain_metadata column names are its
    defaults; doc_id .. chunk_index are its `metadata_columns` (real columns, filterable).

    Chunks go away together with their document (FK ON DELETE CASCADE), and documents with
    their knowledge base - deleting a knowledge base or a document record needs no separate vector cleanup."""

    __tablename__ = VECTOR_TABLE_NAME

    langchain_id = Column(UUID(as_uuid=True), primary_key=True)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(VECTOR_SIZE), nullable=False)
    doc_id = Column(String(36), ForeignKey("documents.doc_id", ondelete="CASCADE"), nullable=False, index=True)
    knowledge_base_id = Column(String(36), nullable=False, index=True)
    external_id = Column(String(100), nullable=True)
    source = Column(String(512), nullable=True)
    chunk_index = Column(Integer, nullable=False)
    langchain_metadata = Column(JSON, nullable=True)

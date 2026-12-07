from __future__ import annotations

import uuid
from typing import List, Optional

from sqlalchemy.orm import joinedload

from apps.documents.models import STATUS_DONE, STATUS_PENDING, DocumentModel
from sql_services.db import Session


def create_document_record(
    knowledge_base_id: str,
    external_id: str | None,
    source: str | None,
    meta: dict | None,
) -> DocumentModel:
    """Insert a new pending document record. Returns it."""
    with Session() as session:
        try:
            document = DocumentModel(
                doc_id=str(uuid.uuid4()),
                knowledge_base_id=knowledge_base_id,
                external_id=external_id,
                source=source,
                status=STATUS_PENDING,
                chunks_count=0,
                meta=meta,
            )
            session.add(document)
            session.commit()
            session.refresh(document)
            return document
        except Exception as e:
            session.rollback()
            raise e


def update_document_for_reingest(doc_id: str, source: str | None, meta: dict | None) -> None:
    """Mark an existing document as pending (re-index in progress) with a new source/metadata."""
    with Session() as session:
        try:
            document = session.query(DocumentModel).filter_by(doc_id=doc_id).first()
            if not document:
                return
            document.source = source
            document.meta = meta
            document.status = STATUS_PENDING
            document.error = None
            session.commit()
        except Exception as e:
            session.rollback()
            raise e


def get_documents_for_knowledge_base(knowledge_base_id: str) -> List[DocumentModel]:
    with Session() as session:
        return session.query(DocumentModel).filter_by(knowledge_base_id=knowledge_base_id).all()


def get_document(knowledge_base_id: str, doc_id: str) -> Optional[DocumentModel]:
    with Session() as session:
        return session.query(DocumentModel).filter_by(knowledge_base_id=knowledge_base_id, doc_id=doc_id).first()


def get_documents_by_external_id(external_id: str, knowledge_base_ids: List[str] | None = None) -> List[DocumentModel]:
    """Documents with the given external_id, optionally limited to the given knowledge bases.
    The knowledge_base relationship is eager-loaded (usable outside the session)."""
    with Session() as session:
        query = (
            session.query(DocumentModel)
            .options(joinedload(DocumentModel.knowledge_base))
            .filter(DocumentModel.external_id == external_id)
        )
        if knowledge_base_ids is not None:
            query = query.filter(DocumentModel.knowledge_base_id.in_(knowledge_base_ids))
        return query.all()


def set_document_status(doc_id: str, status: str, error: str | None = None) -> None:
    with Session() as session:
        try:
            document = session.query(DocumentModel).filter_by(doc_id=doc_id).first()
            if not document:
                return
            document.status = status
            document.error = error
            session.commit()
        except Exception as e:
            session.rollback()
            raise e


def finish_document(doc_id: str, chunks_count: int, content_hash: str) -> None:
    with Session() as session:
        try:
            document = session.query(DocumentModel).filter_by(doc_id=doc_id).first()
            if not document:
                return
            document.status = STATUS_DONE
            document.error = None
            document.chunks_count = chunks_count
            document.content_hash = content_hash
            session.commit()
        except Exception as e:
            session.rollback()
            raise e


def delete_document_record(doc_id: str) -> bool:
    with Session() as session:
        try:
            document = session.query(DocumentModel).filter_by(doc_id=doc_id).first()
            if not document:
                return False
            session.delete(document)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            raise e

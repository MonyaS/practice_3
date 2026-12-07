
from sql_services.models import VectorDocument, Session


def add_document(assistant: 'Assistant', document):
    """Add document to vector database for assistant.

    Args:
        assistant: Assistant object
        document: Document object with metadata
    """
    with Session() as session:
        try:
            vector_doc = VectorDocument(
                assistant_id=assistant.assistant_id,
                milvus_collection=assistant.milvus_collection,
                source=document,
                meta={"source_type": "text"}
            )
            session.add(vector_doc)
            session.commit()
        except Exception as e:
            session.rollback()
            raise e


def get_files_for_assistant(assistant_id) -> 'Thread':
    """Get list of files for certain assistant.

    Args:
        assistant_id: Assistant ID to search for

    Returns:
        Thread object or None if not found
    """
    with Session() as session:
        thread = session.query(VectorDocument).filter_by(assistant_id=str(assistant_id)).all()
        return thread


def get_document_for_assistant(assistant_id, document_id) -> 'VectorDocument':
    """Get single document attached to certain assistant.

    Args:
        assistant_id: Assistant ID the document belongs to
        document_id: Document ID to search for

    Returns:
        VectorDocument object or None if not found
    """
    with Session() as session:
        document = session.query(VectorDocument).filter_by(
            id=document_id, assistant_id=str(assistant_id)
        ).first()
        return document


def delete_document(document_id) -> bool:
    """Delete document record from database.

    Args:
        document_id: Document ID to delete

    Returns:
        True if document was deleted, False if not found
    """
    with Session() as session:
        try:
            document = session.query(VectorDocument).filter_by(id=document_id).first()
            if not document:
                return False
            session.delete(document)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            raise e

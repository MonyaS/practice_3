import asyncio

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_milvus import Milvus
from pymilvus import connections, utility

from apps.documents.milvus_services.documents_service import process_documents
from apps.documents.sql_service import add_document
from config import EMBEDDING_MODEL, MILVUS_DB_HOST, MILVUS_DB_PORT

# Milvus connection url
MILVUS_URI = f"{MILVUS_DB_HOST.get()}:{MILVUS_DB_PORT.get()}"
# Set up embedding model for Milvus
embeddings = HuggingFaceEmbeddings(
    model_name=EMBEDDING_MODEL,
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True}
)
connections.connect(
    alias="default",
    uri=MILVUS_URI
)


def _ensure_event_loop():
    """Ensures the current thread has an active event loop."""
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)


def add_vector_store_for_assistant(assistant_id: str) -> Milvus:
    _ensure_event_loop()
    try:
        connections.connect(
            alias="default",
            uri=MILVUS_URI,
        )
    except Exception:
        pass
    # Create Milvus collection
    vector_store = Milvus(
        embedding_function=embeddings,
        collection_name=assistant_id,
        connection_args={"uri": MILVUS_URI,
                         "alias": "default"},
        drop_old=True,
        auto_id=True
    )
    return vector_store


def get_vector_store_for_assistant(assistant_id: str) -> Milvus:
    _ensure_event_loop()
    try:
        connections.connect(
            alias="default",
            uri=MILVUS_URI,
        )
    except Exception:
        pass
    # Create Milvus collection
    vector_store = Milvus(
        embedding_function=embeddings,
        collection_name=assistant_id,
        connection_args={"uri": MILVUS_URI,
                         "alias": "default"},
        drop_old=False,
        auto_id=True
    )
    return vector_store


def load_documents_for_assistant(assistant: 'Assistant', document_urls):
    # TODO Integrate as separate worker
    # Load documents from URLs and store in Milvus/MySQL
    for doc in document_urls:
        add_document(assistant, doc)
    docs = process_documents(document_urls)
    assistant.vector_store_obj.add_documents(docs)


def delete_document_vectors_for_assistant(assistant: 'Assistant', source: str):
    # Remove all chunks of the document from the assistant's Milvus collection
    if not utility.has_collection(assistant.milvus_collection):
        # No collection in Milvus - no vectors to remove
        return
    escaped_source = source.replace('"', '\\"')
    # langchain Milvus.delete does not raise on failure - it logs and returns False
    deleted = assistant.vector_store_obj.delete(expr=f'source == "{escaped_source}"')
    if not deleted:
        raise RuntimeError(
            f"Failed to delete document vectors from Milvus collection {assistant.milvus_collection}"
        )

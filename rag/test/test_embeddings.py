from __future__ import annotations

from unittest.mock import patch

from apps.documents.vector_search_services import vector_storage_service as storage


@patch.object(storage, "HuggingFaceEmbeddings")
def test_embeddings_are_local_bge_m3_on_cpu_created_once(embeddings_cls):
    with patch.object(storage, "_embeddings", None):
        client = storage.get_embeddings()
        assert storage.get_embeddings() is client

    assert client is embeddings_cls.return_value
    embeddings_cls.assert_called_once_with(
        model_name="BAAI/bge-m3",
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )


def test_vector_size_matches_bge_m3():
    from sql_services.db import Base

    assert storage.EMBEDDING_MODEL == "BAAI/bge-m3"
    assert Base.metadata.tables["document_chunks"].c.embedding.type.dim == 1024

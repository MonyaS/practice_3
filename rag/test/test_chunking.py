from apps.documents.vector_search_services.documents_service import build_chunks


def test_build_chunks_metadata():
    chunks = build_chunks("Short text.", "doc-1", "kb-1", "art-42", "https://f/x.txt")
    assert len(chunks) == 1
    assert chunks[0].metadata == {
        "doc_id": "doc-1",
        "knowledge_base_id": "kb-1",
        "external_id": "art-42",
        "source": "https://f/x.txt",
        "chunk_index": 0,
    }


def test_build_chunks_keeps_missing_fields_as_none():
    # stored as NULL in the nullable external_id / source columns
    chunks = build_chunks("Some text.", "doc-2", "kb-1", None, None)
    assert chunks[0].metadata["external_id"] is None
    assert chunks[0].metadata["source"] is None


def test_build_chunks_splits_long_text_with_sequential_indexes():
    text = " ".join(f"word{i}" for i in range(2000))
    chunks = build_chunks(text, "doc-3", "kb-1", None, None)
    assert len(chunks) > 1
    assert [chunk.metadata["chunk_index"] for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.metadata["doc_id"] == "doc-3" for chunk in chunks)
    assert all(chunk.metadata["knowledge_base_id"] == "kb-1" for chunk in chunks)

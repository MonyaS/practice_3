from __future__ import annotations

from unittest.mock import Mock, patch

from langchain_core.documents import Document

from apps.search.search_service import rerank_candidates, search
from config import RERANKER_CANDIDATES

LOGIT_HIGH = 4.0  # sigmoid ~0.98
LOGIT_MID = 0.0  # sigmoid 0.5
LOGIT_LOW = -4.0  # sigmoid ~0.02


def make_doc(text):
    return Document(page_content=text, metadata={"doc_id": "d", "chunk_index": 0})


@patch("apps.search.search_service.get_reranker")
def test_rerank_sorts_by_relevance_with_sigmoid_scores(get_reranker):
    docs = [make_doc("a"), make_doc("b")]
    get_reranker.return_value.predict.return_value = [LOGIT_MID, LOGIT_HIGH]

    result = rerank_candidates("q", docs, top_n=5, score_threshold=0.0)

    assert [doc.page_content for doc, _ in result] == ["b", "a"]
    assert result[0][1] > 0.97 and result[1][1] == 0.5
    # reranker gets (query, chunk text) pairs in candidate order
    get_reranker.return_value.predict.assert_called_once_with([["q", "a"], ["q", "b"]])


@patch("apps.search.search_service.get_reranker")
def test_rerank_filters_by_threshold(get_reranker):
    docs = [make_doc("a"), make_doc("b"), make_doc("c")]
    get_reranker.return_value.predict.return_value = [LOGIT_HIGH, LOGIT_LOW, 0.5]  # 0.98, 0.02, ~0.62

    result = rerank_candidates("q", docs, top_n=5, score_threshold=0.51)

    assert [doc.page_content for doc, _ in result] == ["a", "c"]
    assert result[0][1] > result[1][1] >= 0.51


@patch("apps.search.search_service.get_reranker")
def test_rerank_threshold_is_inclusive_at_half(get_reranker):
    get_reranker.return_value.predict.return_value = [LOGIT_MID]  # exactly 0.5
    assert len(rerank_candidates("q", [make_doc("a")], top_n=5, score_threshold=0.5)) == 1
    assert rerank_candidates("q", [make_doc("a")], top_n=5, score_threshold=0.51) == []


@patch("apps.search.search_service.get_reranker")
def test_rerank_respects_top_n(get_reranker):
    docs = [make_doc(str(i)) for i in range(4)]
    get_reranker.return_value.predict.return_value = [1.0, 2.0, 3.0, 4.0]

    result = rerank_candidates("q", docs, top_n=2, score_threshold=0.0)

    assert [doc.page_content for doc, _ in result] == ["3", "2"]


@patch("apps.search.search_service.get_reranker")
def test_rerank_empty_candidates_does_not_load_model(get_reranker):
    assert rerank_candidates("q", [], top_n=5, score_threshold=0.3) == []
    get_reranker.assert_not_called()


@patch("apps.search.search_service.get_reranker")
def test_rerank_survives_extreme_logits(get_reranker):
    get_reranker.return_value.predict.return_value = [-1000.0, 1000.0]
    result = rerank_candidates("q", [make_doc("a"), make_doc("b")], top_n=5, score_threshold=0.0)
    assert [(doc.page_content, score) for doc, score in result] == [("b", 1.0), ("a", 0.0)]


@patch("apps.search.search_service.fetch_document_chunks")
@patch("apps.search.search_service.rerank_candidates")
@patch("apps.search.search_service.get_vector_store")
def test_search_overfetches_reranks_and_returns_whole_documents(get_store, rerank, fetch_chunks):
    def chunk(doc_id, index, text):
        return Document(page_content=text, metadata={"doc_id": doc_id, "chunk_index": index, "external_id": doc_id})

    store = Mock()
    get_store.return_value = store
    candidates = [chunk("d1", 0, "web part"), chunk("d2", 0, "other doc"), chunk("d1", 1, "mobile part")]
    store.similarity_search.return_value = candidates
    rerank.return_value = [(candidates[0], 0.9), (candidates[2], 0.85), (candidates[1], 0.8)]
    fetch_chunks.return_value = {"d1": [(1, "mobile part"), (0, "web part")], "d2": [(0, "other doc")]}

    result = search("t-1", "q", limit=5, score_threshold=0.3)

    store.similarity_search.assert_called_once_with("q", k=RERANKER_CANDIDATES, filter={"knowledge_base_id": "t-1"})
    store.similarity_search_with_score.assert_not_called()
    # several chunks may share a document, so more chunks than documents are kept after rerank
    rerank.assert_called_once_with("q", candidates, max(5, RERANKER_CANDIDATES), 0.3)
    fetch_chunks.assert_called_once_with("t-1", ["d1", "d2"])
    assert [(doc.page_content, score) for doc, score in result] == [("web part\nmobile part", 0.9), ("other doc", 0.8)]
    assert result[0][0].metadata == {"doc_id": "d1", "external_id": "d1"}


@patch("apps.search.search_service.fetch_document_chunks")
@patch("apps.search.search_service.rerank_candidates")
@patch("apps.search.search_service.get_vector_store")
def test_search_limits_documents_not_chunks(get_store, rerank, fetch_chunks):
    def chunk(doc_id, index):
        return Document(page_content=f"{doc_id}-{index}", metadata={"doc_id": doc_id, "chunk_index": index})

    get_store.return_value = Mock()
    rerank.return_value = [(chunk("d1", 0), 0.9), (chunk("d1", 1), 0.85), (chunk("d2", 0), 0.8), (chunk("d3", 0), 0.5)]
    fetch_chunks.return_value = {"d1": [(0, "d1-0"), (1, "d1-1")], "d2": [(0, "d2-0")]}

    result = search("t-1", "q", limit=2, score_threshold=0.3)

    fetch_chunks.assert_called_once_with("t-1", ["d1", "d2"])  # limit applies to documents
    assert [(doc.page_content, score) for doc, score in result] == [("d1-0\nd1-1", 0.9), ("d2-0", 0.8)]


@patch("apps.search.search_service.fetch_document_chunks", return_value={})
@patch("apps.search.search_service.rerank_candidates")
@patch("apps.search.search_service.get_vector_store")
def test_search_falls_back_to_hit_text(get_store, rerank, _fetch):
    get_store.return_value = Mock()
    rerank.return_value = [(Document(page_content="lone", metadata={}), 0.6)]

    result = search("t-1", "q", limit=1, score_threshold=0.0)

    assert [(doc.page_content, score) for doc, score in result] == [("lone", 0.6)]


@patch("apps.search.search_service.rerank_candidates", return_value=[])
@patch("apps.search.search_service.get_vector_store")
def test_search_nothing_relevant_returns_empty(get_store, rerank):
    get_store.return_value = Mock()
    assert search("t-1", "q", limit=5, score_threshold=0.9) == []


@patch("apps.search.search_service.get_reranker")
@patch("apps.search.search_service.get_vector_store")
def test_search_without_candidates_returns_empty_and_skips_reranker(get_store, get_reranker):
    get_store.return_value.similarity_search.return_value = []

    assert search("t-1", "q", limit=5, score_threshold=0.3) == []
    get_reranker.assert_not_called()

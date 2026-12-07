from langchain_core.documents import Document

from apps.search.assembly import assemble_document, best_chunk_per_document


def test_assemble_single_chunk():
    assert assemble_document([(0, "  hello world  ")]) == "hello world"


def test_assemble_orders_by_chunk_index_and_removes_overlap():
    # the splitter repeats the tail of a chunk at the start of the next one (chunk_overlap)
    tail = "this sentence is the repeated overlap between chunks"
    chunks = [
        (1, f"{tail} and then the second part continues."),
        (0, f"First part of the text. {tail}"),
    ]
    assert assemble_document(chunks, overlap=60) == (
        f"First part of the text. {tail} and then the second part continues."
    )


def test_assemble_joins_with_newline_when_no_overlap():
    assert assemble_document([(0, "- З веб версії: крок 1"), (1, "- З мобільного додатку: крок 1")]) == (
        "- З веб версії: крок 1\n- З мобільного додатку: крок 1"
    )


def test_assemble_ignores_short_coincidental_match():
    # a 3-char suffix/prefix match is not splitter overlap
    assert assemble_document([(0, "ends with abc"), (1, "abc starts here")]) == "ends with abc\nabc starts here"


def test_assemble_keeps_sentence_punctuation_split_by_the_splitter():
    # RecursiveCharacterTextSplitter puts the ". " separator at the start of the next chunk
    assert assemble_document([(0, "Натисніть Зберегти"), (1, ". Далі оберіть отримувача")]) == (
        "Натисніть Зберегти. Далі оберіть отримувача"
    )


def test_assemble_skips_empty_chunks():
    assert assemble_document([]) == ""
    assert assemble_document([(0, "a"), (1, "   "), (2, "b")]) == "a\nb"


def _hit(doc_id, text, score, **meta):
    return Document(page_content=text, metadata={"doc_id": doc_id, **meta}), score


def test_best_chunk_per_document_keeps_first_hit_and_order():
    hits = [_hit("d1", "c0", 0.9), _hit("d2", "c0", 0.8), _hit("d1", "c1", 0.7), _hit("d3", "c0", 0.6)]
    assert [(doc_id, doc.page_content, score) for doc_id, doc, score in best_chunk_per_document(hits)] == [
        ("d1", "c0", 0.9),
        ("d2", "c0", 0.8),
        ("d3", "c0", 0.6),
    ]


def test_best_chunk_per_document_keeps_chunks_without_doc_id():
    hits = [(Document(page_content="x", metadata={}), 0.5), (Document(page_content="y", metadata={}), 0.4)]
    assert [doc.page_content for _, doc, _ in best_chunk_per_document(hits)] == ["x", "y"]

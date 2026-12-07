"""Rebuild whole documents from their stored chunks.

Internal-mode search returns full documents rather than the single chunk that matched: a
1000-char chunk of a 1350-char FAQ answer is only half the answer, and the other half is
hard to retrieve on its own (no question header, different wording). Chunks are stored with
`doc_id` + `chunk_index`, so the document text can be stitched back together.
"""

from langchain_core.documents import Document

from config import CHUNK_OVERLAP

# Shortest suffix/prefix match treated as splitter overlap rather than coincidence.
MIN_OVERLAP = 20
# The splitter keeps sentence separators (". ", "! ", "? ") at the start of the next chunk,
# so a chunk may begin with the punctuation that ends the previous one.
PUNCTUATION = ".!?,;:"


def assemble_document(chunks: list[tuple[int, str]], overlap: int = CHUNK_OVERLAP) -> str:
    """Join chunk texts in `chunk_index` order, dropping the text the splitter repeated at
    chunk boundaries (`chunk_overlap`). Chunks that do not overlap are joined with a newline."""
    text = ""
    for _index, part in sorted(chunks, key=lambda item: item[0]):
        part = part.strip()
        if not part:
            continue
        if not text:
            text = part
            continue
        longest = min(len(text), len(part), overlap * 2)
        shared = next((n for n in range(longest, MIN_OVERLAP - 1, -1) if text.endswith(part[:n])), 0)
        if shared:
            text += part[shared:]
        elif part[0] in PUNCTUATION:
            text += part
        else:
            text += "\n" + part
    return text


def best_chunk_per_document(hits: list[tuple[Document, float]]) -> list[tuple[str, Document, float]]:
    """Collapse scored chunks (sorted by score desc) to one entry per `doc_id`, keeping the
    best-scoring chunk and the relevance order. Chunks without `doc_id` stay standalone."""
    seen: set[str] = set()
    grouped = []
    for doc, score in hits:
        doc_id = doc.metadata.get("doc_id") or ""
        if doc_id and doc_id in seen:
            continue
        seen.add(doc_id)
        grouped.append((doc_id, doc, score))
    return grouped

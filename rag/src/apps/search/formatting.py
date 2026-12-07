from __future__ import annotations

CHUNK_SEPARATOR = "\n---\n"


def format_internal(results: list[tuple[str, float]]) -> dict[str, str]:
    """Found texts (whole documents, see search_service.search) concatenated into one string,
    in relevance order."""
    return {"result": CHUNK_SEPARATOR.join(text for text, _score in results)}

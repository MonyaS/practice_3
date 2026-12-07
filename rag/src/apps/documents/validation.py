# No heavy imports here on purpose - keeps the module unit-testable
from __future__ import annotations

from apps.documents.docs import CreateDocumentItem, UpdateDocumentRequest


def validate_content(item: CreateDocumentItem | UpdateDocumentRequest) -> str | None:
    """The document text must not be blank. Returns an error message or None."""
    if not item.content.strip():
        return "'content' must not be blank."
    return None

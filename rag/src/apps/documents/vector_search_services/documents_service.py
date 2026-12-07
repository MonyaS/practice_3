from typing import List

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import CHUNK_OVERLAP, CHUNK_SIZE

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
)


def build_chunks(
    text: str, doc_id: str, knowledge_base_id: str, external_id: str | None, source: str | None
) -> List[Document]:
    """Split document text into chunks; metadata keys match the chunk table's columns."""
    base_doc = Document(
        page_content=text,
        metadata={
            "doc_id": doc_id,
            "knowledge_base_id": knowledge_base_id,
            "external_id": external_id,
            "source": source,
        },
    )
    chunks = text_splitter.split_documents([base_doc])
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i
    return chunks

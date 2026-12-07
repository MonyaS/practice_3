import math
from typing import Type, Any

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from config import RERANKER_MODEL, RERANKER_CANDIDATES, RERANKER_SCORE_THRESHOLD

_reranker = None


def _get_reranker():
    """Lazily load the cross-encoder reranker (heavy model, loaded once)."""
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder(RERANKER_MODEL, device="cpu")
    return _reranker


class VectorSearchInput(BaseModel):
    query: str = Field(description="The semantic search query to look up relevant context in the database.")
    records_number: int = Field(description="Number of records that will be returned.", default=5)


class VectorSearchTool(BaseTool):
    name: str = "search_for_context"
    description: str = "Search for context in local vector db that connected to assistant."
    args_schema: Type[BaseModel] = VectorSearchInput
    vector_store: Any = Field(exclude=True)

    context_window: int = 1

    def __init__(self, vector_store: Any, **kwargs):
        super().__init__(vector_store=vector_store, **kwargs)

    def get_expanded_chunk(self, chunk):
        """
        Get expanded version of the chunk +- self.context_window chunks
        Args:
            chunk: chunk from milvus db

        Returns:

        """
        doc_id = chunk.metadata["doc_id"]
        chunk_index = chunk.metadata["chunk_index"]

        start = chunk_index - self.context_window
        end = chunk_index + self.context_window

        expr = f'''
        doc_id == "{doc_id}"
        and chunk_index >= {start}
        and chunk_index <= {end}
        '''

        collection = self.vector_store.col

        results = collection.query(
            expr=expr,
            output_fields=[
                "text",
                "doc_id",
                "chunk_index",
                "source"
            ]
        )
        # Milvus query() does not guarantee row order, so sort by chunk_index
        # to keep the expanded context in its original reading order.
        results.sort(key=lambda doc: doc["chunk_index"])
        # get text from pages
        text = ""
        for doc in results:
            text += " " + doc["text"] + " "
        return text

    def _rerank(self, query: str, candidates: list, top_n: int) -> list:
        """Rerank candidates with the cross-encoder, drop ones below the
        relevance threshold, and keep the best top_n as (doc, score) pairs."""
        reranker = _get_reranker()
        pairs = [[query, doc.page_content] for doc in candidates]
        scores = reranker.predict(pairs)
        # Cross-encoder returns raw logits; sigmoid maps them to a 0..1 relevance.
        scored = [(doc, 1 / (1 + math.exp(-float(score)))) for doc, score in zip(candidates, scores)]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        relevant = [pair for pair in scored if pair[1] >= RERANKER_SCORE_THRESHOLD]
        return relevant[:top_n]

    def _run(self, query: str, records_number: int = 5) -> str:
        """Execute the similarity search synchronously."""
        try:
            # Over-fetch candidates, then rerank with the cross-encoder so the
            # chunks actually handed to the model are the most relevant ones.
            candidates = self.vector_store.similarity_search(query, k=RERANKER_CANDIDATES)

            if not candidates:
                return "No relevant context found."

            results = self._rerank(query, candidates, records_number)

            if not results:
                return "No relevant context found."

            # Label each block with its source document so the model can cite it.
            blocks = []
            for doc, _score in results:
                source = doc.metadata.get("source", "unknown")
                blocks.append(f"[source: {source}]\n{self.get_expanded_chunk(doc)}")
            text = "Search result from the database:\n" + "\n---\n".join(blocks)
            return text
        except Exception as e:
            return f"Error querying the database: {str(e)}"

    async def _arun(self, query: str, records_number: int = 5) -> str:
        """Optional: Asynchronous version if your vector store supports async (e.g., asimilarity_search)"""
        return self._run(query, records_number)

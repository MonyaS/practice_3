"""Reranker behind `search_service.get_reranker()`: the local `BAAI/bge-reranker-v2-m3` cross-encoder
on CPU. `predict([[query, text], ...])` returns the raw logit for each pair (the sigmoid and the
threshold are applied in `search_service.rerank_candidates`)."""

from __future__ import annotations

from apps.common.logger import get_logger

log = get_logger()


class CrossEncoderReranker:
    def __init__(self, model_name: str) -> None:
        # Imported here: sentence-transformers pulls in torch, which tests and tools that never
        # rerank should not pay for.
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model_name, device="cpu")
        log.info(f"Reranker: {model_name} (cpu)")

    def predict(self, pairs: list[list[str]]) -> list[float]:
        """Logits, one per [query, text] pair, in input order."""
        if not pairs:
            return []
        # CrossEncoder applies a sigmoid by default for single-label models; identity keeps logits.
        scores = self.model.predict(pairs, activation_fct=lambda logits: logits)
        return [float(score) for score in scores]

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

from apps.search import search_service
from apps.search.reranker import CrossEncoderReranker


def fake_sentence_transformers(scores):
    cross_encoder = Mock()
    cross_encoder.return_value.predict.return_value = scores
    return SimpleNamespace(CrossEncoder=cross_encoder)


def test_reranker_loads_cpu_cross_encoder_and_returns_logits():
    module = fake_sentence_transformers([2.5, -1.0])
    with patch.dict(sys.modules, {"sentence_transformers": module}):
        reranker = CrossEncoderReranker("BAAI/bge-reranker-v2-m3")
        scores = reranker.predict([["q", "a"], ["q", "b"]])

    module.CrossEncoder.assert_called_once_with("BAAI/bge-reranker-v2-m3", device="cpu")
    assert scores == [2.5, -1.0]
    predict = module.CrossEncoder.return_value.predict
    assert predict.call_args.args == ([["q", "a"], ["q", "b"]],)
    # identity activation: raw logits, not the default sigmoid (that is applied in search_service)
    assert predict.call_args.kwargs["activation_fct"](7) == 7


def test_reranker_predict_empty_does_not_call_the_model():
    module = fake_sentence_transformers([])
    with patch.dict(sys.modules, {"sentence_transformers": module}):
        reranker = CrossEncoderReranker("m")
        assert reranker.predict([]) == []
    module.CrossEncoder.return_value.predict.assert_not_called()


@patch("apps.search.search_service.CrossEncoderReranker")
def test_get_reranker_creates_model_once(reranker_cls):
    with patch.object(search_service, "_reranker", None):
        first = search_service.get_reranker()
        second = search_service.get_reranker()
    assert first is second is reranker_cls.return_value
    reranker_cls.assert_called_once_with(search_service.RERANKER_MODEL)


def test_sigmoid_values():
    assert search_service.sigmoid(0) == 0.5
    assert 0.88 < search_service.sigmoid(2) < 0.89
    assert search_service.sigmoid(-2) < 0.12

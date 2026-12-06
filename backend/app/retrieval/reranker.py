"""Cross-encoder reranking using BAAI/bge-reranker-v2-m3."""

from __future__ import annotations

import logging
from functools import lru_cache
from threading import Lock
from typing import Protocol, runtime_checkable

from app.config import Settings, get_settings
from app.retrieval.interfaces import RetrievedChunk

logger = logging.getLogger(__name__)


@runtime_checkable
class RerankerProtocol(Protocol):
    """Interface for query-document cross-encoder rerankers."""

    def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        top_k: int = 6,
    ) -> list[RetrievedChunk]:
        """Score query-chunk pairs and return top_k chunks ordered by relevance."""
        ...


class BGECrossEncoderReranker:
    """Lazy-loaded singleton cross-encoder reranker backed by BAAI/bge-reranker-v2-m3."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3") -> None:
        self._model_name = model_name
        self._model = None
        self._load_lock = Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_model(self):
        with self._load_lock:
            if self._model is None:
                from sentence_transformers import CrossEncoder

                logger.info("Loading cross-encoder reranker model: %s", self._model_name)
                self._model = CrossEncoder(self._model_name)
        return self._model

    def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        top_k: int = 6,
    ) -> list[RetrievedChunk]:
        """Rerank retrieved chunks using cross-encoder relevance scores."""
        if not chunks or top_k <= 0:
            return []

        model = self._get_model()
        pairs = [(query, chunk.content) for chunk in chunks]
        scores = model.predict(pairs, show_progress_bar=False)

        scored: list[tuple[float, RetrievedChunk]] = []
        for chunk, raw_score in zip(chunks, scores):
            numeric_score = float(raw_score)
            item = chunk.model_copy(deep=True)
            item.score = numeric_score
            item.metadata = {
                **item.metadata,
                "reranker_model": self._model_name,
                "rerank_score": numeric_score,
            }
            scored.append((numeric_score, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:top_k]]


@lru_cache(maxsize=4)
def _cached_reranker(model_name: str) -> BGECrossEncoderReranker:
    return BGECrossEncoderReranker(model_name=model_name)


def get_reranker(settings: Settings | None = None) -> BGECrossEncoderReranker:
    """Return a cached BGECrossEncoderReranker instance."""
    cfg = settings or get_settings()
    return _cached_reranker(cfg.RERANKER_MODEL)

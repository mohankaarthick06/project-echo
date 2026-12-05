"""Hugging Face query embedding service aligned with Member 1's configuration."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Protocol, runtime_checkable

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Shared embedding interface compatible with Member 1's ingestion service."""

    @property
    def model_name(self) -> str:
        """Return the configured embedding model identifier."""
        ...

    @property
    def dimension(self) -> int:
        """Return the expected embedding vector dimension (384)."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Generate a normalized embedding vector for a single query string."""
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate normalized embedding vectors for a batch of document texts."""
        ...


class HuggingFaceEmbeddingService:
    """Singleton-friendly SentenceTransformers embedding service using pretrained weights."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        expected_dimension: int = 384,
        normalize: bool = True,
    ) -> None:
        self._model_name = model_name
        self._expected_dimension = expected_dimension
        self._normalize = normalize
        self._model = None

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._expected_dimension

    def _get_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading Hugging Face embedding model: %s", self._model_name)
            self._model = SentenceTransformer(self._model_name)
        return self._model

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query using the cached Hugging Face SentenceTransformer."""
        if not text or not text.strip():
            raise ValueError("Cannot generate embedding for empty query text.")
        model = self._get_model()
        vector = model.encode(
            text.strip(),
            normalize_embeddings=self._normalize,
            show_progress_bar=False,
        )
        result = [float(x) for x in vector.tolist()]
        if len(result) != self._expected_dimension:
            raise ValueError(
                f"Expected {self._expected_dimension}-dim embedding, got {len(result)}"
            )
        return result

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts in one batch using the cached model."""
        if not texts:
            return []
        cleaned = [t.strip() for t in texts]
        model = self._get_model()
        vectors = model.encode(
            cleaned,
            normalize_embeddings=self._normalize,
            show_progress_bar=False,
        )
        results = [[float(x) for x in row] for row in vectors.tolist()]
        for vec in results:
            if len(vec) != self._expected_dimension:
                raise ValueError(
                    f"Expected {self._expected_dimension}-dim embedding, got {len(vec)}"
                )
        return results


@lru_cache(maxsize=4)
def _cached_embedding_service(
    model_name: str, expected_dimension: int, normalize: bool
) -> HuggingFaceEmbeddingService:
    return HuggingFaceEmbeddingService(
        model_name=model_name,
        expected_dimension=expected_dimension,
        normalize=normalize,
    )


def get_embedding_service(settings: Settings | None = None) -> HuggingFaceEmbeddingService:
    """Return a cached HuggingFaceEmbeddingService instance so weights load once."""
    cfg = settings or get_settings()
    return _cached_embedding_service(
        cfg.EMBEDDING_MODEL,
        cfg.EMBEDDING_DIMENSION,
        cfg.EMBEDDING_NORMALIZE,
    )

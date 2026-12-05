"""Maximum Marginal Relevance (MMR) selection for relevance and chunk diversity."""

from __future__ import annotations

import numpy as np

from app.rag.embeddings import EmbeddingProvider
from app.retrieval.interfaces import RetrievedChunk


def _cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / denom)


class MMRSelector:
    """Selects diverse yet relevant chunks using Maximal Marginal Relevance."""

    def __init__(self, embedding_provider: EmbeddingProvider, lambda_mult: float = 0.7) -> None:
        if not 0.0 <= lambda_mult <= 1.0:
            raise ValueError("lambda_mult must be between 0.0 and 1.0")
        self._embeddings = embedding_provider
        self._lambda = lambda_mult

    def select(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        top_k: int = 5,
    ) -> list[RetrievedChunk]:
        """Return up to top_k chunks maximizing lambda*sim(q, d) - (1-lambda)*max_sim(d, selected)."""
        if not chunks or top_k <= 0:
            return []
        if len(chunks) <= top_k:
            return list(chunks)

        query_vec = np.asarray(self._embeddings.embed_query(query), dtype=np.float32)

        missing_indices = [idx for idx, c in enumerate(chunks) if c.embedding is None]
        if missing_indices:
            texts = [chunks[idx].content for idx in missing_indices]
            computed = self._embeddings.embed_documents(texts)
            for idx, vec in zip(missing_indices, computed):
                chunks[idx].embedding = vec

        doc_vecs = [np.asarray(c.embedding, dtype=np.float32) for c in chunks]
        query_sims = [_cosine_similarity(query_vec, vec) for vec in doc_vecs]

        selected_indices: list[int] = []
        remaining_indices = list(range(len(chunks)))

        # Seed with the highest query-similarity candidate (preserving reranker order on ties)
        best_first = max(remaining_indices, key=lambda idx: query_sims[idx])
        selected_indices.append(best_first)
        remaining_indices.remove(best_first)

        while remaining_indices and len(selected_indices) < top_k:
            best_idx = remaining_indices[0]
            best_mmr_score = float("-inf")
            for idx in remaining_indices:
                redundancy = max(
                    _cosine_similarity(doc_vecs[idx], doc_vecs[sel])
                    for sel in selected_indices
                )
                mmr_score = self._lambda * query_sims[idx] - (1.0 - self._lambda) * redundancy
                if mmr_score > best_mmr_score:
                    best_mmr_score = mmr_score
                    best_idx = idx
            selected_indices.append(best_idx)
            remaining_indices.remove(best_idx)

        results: list[RetrievedChunk] = []
        for idx in selected_indices:
            item = chunks[idx].model_copy(deep=True)
            item.metadata = {**item.metadata, "mmr_selected": True}
            results.append(item)
        return results

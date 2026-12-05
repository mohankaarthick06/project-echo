"""Hybrid retrieval combining dense semantic and sparse BM25 results using RRF."""

from __future__ import annotations

from collections import defaultdict

from app.retrieval.interfaces import RetrievedChunk, RetrieverProtocol


def reciprocal_rank_fusion(
    ranked_lists: list[list[RetrievedChunk]],
    rrf_k: int = 60,
    top_k: int = 15,
) -> list[RetrievedChunk]:
    """Merge multiple ranked chunk lists with Reciprocal Rank Fusion and deduplicate by chunk_id."""
    if rrf_k <= 0:
        raise ValueError("rrf_k must be a positive integer")
    if top_k <= 0:
        return []

    fused_scores: dict[str, float] = defaultdict(float)
    best_chunk_by_id: dict[str, RetrievedChunk] = {}
    methods_by_id: dict[str, list[str]] = defaultdict(list)

    for result_list in ranked_lists:
        seen_in_list: set[str] = set()
        for rank, chunk in enumerate(result_list, start=1):
            if chunk.chunk_id in seen_in_list:
                continue
            seen_in_list.add(chunk.chunk_id)

            fused_scores[chunk.chunk_id] += 1.0 / (rrf_k + rank)
            if chunk.retrieval_method not in methods_by_id[chunk.chunk_id]:
                methods_by_id[chunk.chunk_id].append(chunk.retrieval_method)

            existing = best_chunk_by_id.get(chunk.chunk_id)
            if existing is None:
                best_chunk_by_id[chunk.chunk_id] = chunk.model_copy(deep=True)
            elif existing.embedding is None and chunk.embedding is not None:
                best_chunk_by_id[chunk.chunk_id].embedding = chunk.embedding

    merged: list[RetrievedChunk] = []
    for chunk_id, total_rrf_score in sorted(
        fused_scores.items(), key=lambda item: item[1], reverse=True
    )[:top_k]:
        item = best_chunk_by_id[chunk_id]
        item.score = total_rrf_score
        item.retrieval_method = "+".join(methods_by_id[chunk_id]) or "hybrid_rrf"
        item.metadata = {
            **item.metadata,
            "rrf_score": total_rrf_score,
            "retrieval_sources": methods_by_id[chunk_id],
        }
        merged.append(item)

    return merged


class HybridRetriever:
    """Combines dense semantic retrieval and BM25 keyword retrieval via RRF."""

    def __init__(
        self,
        semantic_retriever: RetrieverProtocol,
        keyword_retriever: RetrieverProtocol,
        rrf_k: int = 60,
    ) -> None:
        self._semantic = semantic_retriever
        self._keyword = keyword_retriever
        self._rrf_k = rrf_k

    def retrieve(
        self,
        query: str,
        organization_id: str,
        project_id: str,
        top_k: int = 15,
        knowledge_types: list[str] | None = None,
        extra_queries: list[str] | None = None,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Run dense + sparse retrieval across primary and optional expanded queries, then fuse."""
        queries = [query]
        if extra_queries:
            for extra in extra_queries:
                cleaned = extra.strip()
                if cleaned and cleaned not in queries:
                    queries.append(cleaned)

        ranked_lists: list[list[RetrievedChunk]] = []
        per_retriever_k = max(top_k, 10)
        document_filter = {"document_ids": document_ids} if document_ids else {}
        for q in queries:
            dense_hits = self._semantic.retrieve(
                query=q,
                organization_id=organization_id,
                project_id=project_id,
                top_k=per_retriever_k,
                knowledge_types=knowledge_types,
                **document_filter,
            )
            if dense_hits:
                ranked_lists.append(dense_hits)

            sparse_hits = self._keyword.retrieve(
                query=q,
                organization_id=organization_id,
                project_id=project_id,
                top_k=per_retriever_k,
                knowledge_types=knowledge_types,
                **document_filter,
            )
            if sparse_hits:
                ranked_lists.append(sparse_hits)

        if not ranked_lists:
            return []

        fused = reciprocal_rank_fusion(ranked_lists, rrf_k=self._rrf_k, top_k=top_k)
        # Defense-in-depth access check
        return [
            c
            for c in fused
            if c.organization_id == organization_id and c.project_id == project_id
        ]

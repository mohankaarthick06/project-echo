"""Tests for semantic, BM25, hybrid RRF, reranking, MMR, compression, and tenant isolation."""

from __future__ import annotations

from types import SimpleNamespace
import pytest

from app.rag.embeddings import HuggingFaceEmbeddingService
from app.retrieval.compression import ContextualCompressor
from app.retrieval.hybrid import HybridRetriever, reciprocal_rank_fusion
from app.retrieval.interfaces import InMemoryChunkRepository, RetrievedChunk
from app.retrieval.keyword import BM25KeywordRetriever
from app.retrieval.mmr import MMRSelector
from app.retrieval.reranker import BGECrossEncoderReranker
from app.retrieval.semantic import QdrantSemanticRetriever, RetrievalBackendError


class _DummyEmbeddingProvider:
    model_name = "dummy"
    dimension = 4

    def embed_query(self, text: str) -> list[float]:
        lower = text.lower()
        if "pgbouncer" in lower or "pool" in lower or "postgres" in lower:
            return [1.0, 0.0, 0.0, 0.0]
        if "qdrant" in lower or "vector" in lower:
            return [0.0, 1.0, 0.0, 0.0]
        return [0.0, 0.0, 1.0, 0.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]


class _FakeQdrantClient:
    def __init__(self, chunks: list[RetrievedChunk]) -> None:
        self._chunks = chunks
        self.last_filter = None

    def get_collections(self):
        return SimpleNamespace(collections=[])

    def query_points(self, collection_name, query, query_filter, limit, with_payload=True):
        self.last_filter = query_filter
        # Intentionally return ALL chunks (even cross-tenant) to prove client-side defense-in-depth too
        points = []
        for idx, c in enumerate(self._chunks[:limit]):
            points.append(
                SimpleNamespace(
                    id=c.chunk_id,
                    score=0.95 - idx * 0.05,
                    payload={
                        "chunk_id": c.chunk_id,
                        "document_id": c.document_id,
                        "organization_id": c.organization_id,
                        "project_id": c.project_id,
                        "content": c.content,
                        "source_name": c.filename,
                        "page_number": c.page_number,
                        "source_location": c.source_location,
                        "knowledge_type": c.knowledge_type,
                        "indexed": c.metadata.get("indexed", True),
                    },
                )
            )
        return SimpleNamespace(points=points)


def test_qdrant_semantic_retriever_enforces_filters_and_isolation(sample_chunks) -> None:
    fake_client = _FakeQdrantClient(sample_chunks)
    retriever = QdrantSemanticRetriever(
        embedding_provider=_DummyEmbeddingProvider(),
        client=fake_client,
        collection_name="echo_chunks",
    )
    assert retriever.is_available() is True

    results = retriever.retrieve(
        query="PgBouncer connection pool",
        organization_id="org_alpha",
        project_id="proj_1",
        top_k=10,
    )
    assert len(results) == 4
    assert all(
        c.organization_id == "org_alpha"
        and c.project_id == "proj_1"
        and c.metadata.get("indexed") is True
        for c in results
    )
    assert fake_client.last_filter is not None
    filter_keys = [cond.key for cond in fake_client.last_filter.must]
    assert "organization_id" in filter_keys
    assert "project_id" in filter_keys
    assert "indexed" in filter_keys


def test_qdrant_unavailable_raises_backend_error() -> None:
    class _BrokenQdrantClient:
        def get_collections(self):
            raise ConnectionError("connection refused")

        def query_points(self, **kwargs):
            raise ConnectionError("connection refused")

    retriever = QdrantSemanticRetriever(
        embedding_provider=_DummyEmbeddingProvider(),
        client=_BrokenQdrantClient(),
    )
    assert retriever.is_available() is False
    with pytest.raises(RetrievalBackendError):
        retriever.retrieve("test", organization_id="org_alpha", project_id="proj_1")


def test_bm25_keyword_retrieval_and_isolation(chunk_repo: InMemoryChunkRepository) -> None:
    bm25 = BM25KeywordRetriever(chunk_repo)
    hits = bm25.retrieve(
        query="PgBouncer transaction pooling",
        organization_id="org_alpha",
        project_id="proj_1",
        top_k=5,
    )
    assert len(hits) >= 2
    assert hits[0].retrieval_method == "bm25"
    assert all(h.organization_id == "org_alpha" and h.project_id == "proj_1" for h in hits)
    assert not any(h.chunk_id in {"chunk_other_proj", "chunk_other_org"} for h in hits)


def test_hybrid_rrf_deduplicates_and_merges_scores(chunk_repo: InMemoryChunkRepository, sample_chunks) -> None:
    fake_qdrant = _FakeQdrantClient(sample_chunks)
    semantic = QdrantSemanticRetriever(
        embedding_provider=_DummyEmbeddingProvider(),
        client=fake_qdrant,
    )
    keyword = BM25KeywordRetriever(chunk_repo)
    hybrid = HybridRetriever(semantic_retriever=semantic, keyword_retriever=keyword, rrf_k=60)

    fused = hybrid.retrieve(
        query="PgBouncer connection pool",
        organization_id="org_alpha",
        project_id="proj_1",
        top_k=10,
    )
    ids = [c.chunk_id for c in fused]
    assert len(ids) == len(set(ids))  # deduplicated
    assert fused[0].score > 0
    assert "rrf_score" in fused[0].metadata


def test_mmr_promotes_diversity_over_duplicate_chunks(sample_chunks) -> None:
    class _MultiAspectEmbeddings:
        model_name = "dummy"
        dimension = 4

        def embed_query(self, text: str) -> list[float]:
            return [0.8, 0.6, 0.0, 0.0]

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return [[0.0, 0.0, 1.0, 0.0] for _ in texts]

    # chunk_001 and chunk_003 have identical embeddings; chunk_004 covers the second aspect
    candidates = [sample_chunks[0], sample_chunks[2], sample_chunks[3]]
    candidates[0].embedding = [1.0, 0.0, 0.0, 0.0]
    candidates[1].embedding = [1.0, 0.0, 0.0, 0.0]
    candidates[2].embedding = [0.0, 1.0, 0.0, 0.0]

    mmr = MMRSelector(embedding_provider=_MultiAspectEmbeddings(), lambda_mult=0.5)
    selected = mmr.select("PgBouncer and Qdrant architecture", candidates, top_k=2)
    selected_ids = {c.chunk_id for c in selected}
    # Should pick one PgBouncer chunk + the diverse chunk_004 rather than both identical chunks
    assert "chunk_004" in selected_ids


def test_contextual_compressor_preserves_citation_metadata(sample_chunks) -> None:
    long_chunk = sample_chunks[0].model_copy(deep=True)
    long_chunk.content = (
        "The office cafeteria switched coffee suppliers in January. "
        "We also updated team seating arrangements on floor three. "
        "During Q1, the team resolved the PostgreSQL connection pool exhaustion by introducing PgBouncer. "
        "SQLAlchemy max_overflow was capped at 10 to prevent connection storms. "
        "Holiday schedules were circulated separately."
    )
    compressor = ContextualCompressor(max_sentences_per_chunk=2)
    compressed = compressor.compress("How was PostgreSQL connection pool exhaustion resolved?", [long_chunk])

    assert len(compressed) == 1
    out = compressed[0]
    assert "PgBouncer" in out.content
    assert "cafeteria" not in out.content
    assert out.document_id == long_chunk.document_id
    assert out.chunk_id == long_chunk.chunk_id
    assert out.filename == long_chunk.filename
    assert out.page_number == long_chunk.page_number


def test_bge_reranker_orders_by_cross_encoder_score(sample_chunks) -> None:
    class _FakeCrossEncoder:
        def predict(self, pairs, show_progress_bar=False):
            # Score chunk_002 highest for migration checklist query
            return [0.1 if "PgBouncer" in doc else 0.98 for _, doc in pairs]

    reranker = BGECrossEncoderReranker("BAAI/bge-reranker-v2-m3")
    reranker._model = _FakeCrossEncoder()

    reranked = reranker.rerank(
        query="migration checklist",
        chunks=[sample_chunks[0], sample_chunks[1]],
        top_k=2,
    )
    assert reranked[0].chunk_id == "chunk_002"
    assert reranked[0].metadata["reranker_model"] == "BAAI/bge-reranker-v2-m3"

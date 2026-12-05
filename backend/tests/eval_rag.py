"""Retrieval and RAG evaluation metrics (Precision@K, Recall@K, MRR, NDCG@K, Citation Accuracy)."""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.retrieval.interfaces import InMemoryChunkRepository, RetrievedChunk
from app.retrieval.keyword import BM25KeywordRetriever


def precision_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = retrieved_ids[:k]
    if not top:
        return 0.0
    return sum(1 for cid in top if cid in relevant_ids) / len(top)


def recall_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids:
        return 0.0
    top = retrieved_ids[:k]
    return sum(1 for cid in top if cid in relevant_ids) / len(relevant_ids)


def mean_reciprocal_rank(ranked_runs: list[list[str]], relevant_sets: list[set[str]]) -> float:
    if not ranked_runs:
        return 0.0
    total = 0.0
    for retrieved_ids, rel_ids in zip(ranked_runs, relevant_sets):
        for rank, cid in enumerate(retrieved_ids, start=1):
            if cid in rel_ids:
                total += 1.0 / rank
                break
    return total / len(ranked_runs)


def ndcg_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    top = retrieved_ids[:k]
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, cid in enumerate(top, start=1)
        if cid in relevant_ids
    )
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0


def citation_accuracy(cited_doc_ids: set[str], valid_doc_ids: set[str]) -> float:
    """Fraction of emitted citations that map to real source documents."""
    if not cited_doc_ids:
        return 1.0
    return sum(1 for doc_id in cited_doc_ids if doc_id in valid_doc_ids) / len(cited_doc_ids)


@dataclass(frozen=True)
class EvalSample:
    query: str
    relevant_chunk_ids: set[str]


def run_benchmark() -> dict[str, float]:
    """Run a reproducible retrieval evaluation benchmark over sample organizational records."""
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            document_id="d1",
            organization_id="org_eval",
            project_id="proj_eval",
            content="PgBouncer transaction pooling fixed PostgreSQL connection pool exhaustion.",
            filename="db_postmortem.pdf",
            page_number=3,
        ),
        RetrievedChunk(
            chunk_id="c2",
            document_id="d2",
            organization_id="org_eval",
            project_id="proj_eval",
            content="Alembic migration runbook requires logical snapshots before schema DDL.",
            filename="migration_runbook.docx",
            page_number=2,
        ),
        RetrievedChunk(
            chunk_id="c3",
            document_id="d3",
            organization_id="org_eval",
            project_id="proj_eval",
            content="Qdrant uses 384-dim all-MiniLM-L6-v2 embeddings with cosine similarity.",
            filename="vector_arch.pdf",
            page_number=7,
        ),
    ]
    dataset = [
        EvalSample("PgBouncer PostgreSQL pool exhaustion", {"c1"}),
        EvalSample("Alembic schema migration snapshot", {"c2"}),
        EvalSample("Qdrant all-MiniLM-L6-v2 embeddings", {"c3"}),
    ]

    retriever = BM25KeywordRetriever(InMemoryChunkRepository(chunks))
    k = 3
    p_scores, r_scores, n_scores, runs, rels = [], [], [], [], []
    for sample in dataset:
        hits = retriever.retrieve(
            sample.query,
            organization_id="org_eval",
            project_id="proj_eval",
            top_k=k,
        )
        ids = [h.chunk_id for h in hits]
        runs.append(ids)
        rels.append(sample.relevant_chunk_ids)
        p_scores.append(precision_at_k(ids, sample.relevant_chunk_ids, k))
        r_scores.append(recall_at_k(ids, sample.relevant_chunk_ids, k))
        n_scores.append(ndcg_at_k(ids, sample.relevant_chunk_ids, k))

    return {
        f"precision@{k}": sum(p_scores) / len(p_scores),
        f"recall@{k}": sum(r_scores) / len(r_scores),
        "mrr": mean_reciprocal_rank(runs, rels),
        f"ndcg@{k}": sum(n_scores) / len(n_scores),
    }


def test_retrieval_evaluation_metrics() -> None:
    metrics = run_benchmark()
    assert metrics["recall@3"] == 1.0
    assert metrics["mrr"] == 1.0
    assert metrics["ndcg@3"] == 1.0
    assert citation_accuracy({"d1", "d2"}, {"d1", "d2", "d3"}) == 1.0


if __name__ == "__main__":
    print(run_benchmark())

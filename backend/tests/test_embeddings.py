"""Tests for Hugging Face sentence-transformers/all-MiniLM-L6-v2 query embeddings."""

from __future__ import annotations

import math

from app.rag.embeddings import HuggingFaceEmbeddingService, get_embedding_service


def test_embedding_service_singleton_and_real_384_dim_vectors() -> None:
    svc_a = get_embedding_service()
    svc_b = get_embedding_service()
    assert svc_a is svc_b
    assert isinstance(svc_a, HuggingFaceEmbeddingService)
    assert svc_a.model_name == "sentence-transformers/all-MiniLM-L6-v2"
    assert svc_a.dimension == 384

    vec = svc_a.embed_query("How was the PostgreSQL connection pool issue fixed?")
    assert len(vec) == 384
    norm = math.sqrt(sum(x * x for x in vec))
    assert math.isclose(norm, 1.0, rel_tol=1e-3)

    batch = svc_a.embed_documents(
        [
            "PgBouncer solved database connection exhaustion.",
            "React Tailwind frontend dashboard design.",
        ]
    )
    assert len(batch) == 2
    assert all(len(v) == 384 for v in batch)

    # Semantically related texts should have higher cosine similarity than unrelated ones
    sim_related = sum(a * b for a, b in zip(vec, batch[0]))
    sim_unrelated = sum(a * b for a, b in zip(vec, batch[1]))
    assert sim_related > sim_unrelated

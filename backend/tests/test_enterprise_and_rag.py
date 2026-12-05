from app.services.embedding import EmbeddingService
from app.services.vectors import LocalFaissVectorStore
from app.schemas import Chunk

SCOPE = {"organization_id": "org_a", "project_id": "proj"}


def test_local_faiss_store_and_hash_embeddings(tmp_path):
    embedder = EmbeddingService("hash", 64, 4, backend="hash")
    vecs = embedder.embed(["Qdrant hybrid retrieval with BM25", "Pizza recipe with mozzarella"])
    assert len(vecs) == 2
    assert len(vecs[0]) == 64

    store = LocalFaissVectorStore(tmp_path, "test_col", 64)
    c1 = Chunk(
        chunk_id="c1", document_id="d1", organization_id="org_a", project_id="proj",
        content="Qdrant hybrid retrieval with BM25", page_number=None,
        source_name="slack.txt", knowledge_type="slack_message",
    )
    c2 = Chunk(
        chunk_id="c2", document_id="d2", organization_id="org_a", project_id="proj",
        content="Pizza recipe with mozzarella", page_number=None,
        source_name="notes.txt", knowledge_type="knowledge_base",
    )
    store.stage_chunks([c1, c2], vecs)
    assert store.list_chunks("org_a", "proj")[0] == []
    store.publish_document("org_a", "proj", "d1")
    store.publish_document("org_a", "proj", "d2")

    q_vec = embedder.embed(["Qdrant BM25 retrieval"])[0]
    hits = store.search("org_a", "proj", q_vec, limit=2)
    assert hits[0].chunk.chunk_id == "c1"

    # Persistence across reload
    reloaded = LocalFaissVectorStore(tmp_path, "test_col", 64)
    chunks, _ = reloaded.list_chunks("org_a", "proj", knowledge_types=["slack_message"])
    assert [c.chunk_id for c in chunks] == ["c1"]


def test_enterprise_ingest_hybrid_search_ref_expansion_and_rag(client):
    # Load built-in multi-source demo corpus
    res = client.post("/api/v1/enterprise/load-demo", params=SCOPE)
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["ingested_count"] == 7
    assert data["total_chunks"] >= 7

    # Stats endpoint
    stats = client.get("/api/v1/enterprise/stats", params=SCOPE).json()["data"]
    assert stats["total_documents"] == 7
    assert "email" in stats["by_knowledge_type"]
    assert "slack_message" in stats["by_knowledge_type"]

    # Hybrid search with filter + reference expansion
    search = client.post("/api/v1/retrieval/search", json={
        **SCOPE,
        "query": "Qdrant 384 all-MiniLM-L6-v2 cutover deadline",
        "top_k": 4,
        "mode": "hybrid",
        "expand_references": True,
    })
    assert search.status_code == 200, search.text
    hits = search.json()["data"]["results"]
    assert len(hits) >= 2
    ext_ids = {h["external_doc_id"] for h in hits}
    assert "dsid_email_001" in ext_ids or "dsid_slack_001" in ext_ids

    # Grounded Q&A
    ask = client.post("/api/v1/qa/ask", json={
        **SCOPE,
        "question": "What is the cutover deadline for the Qdrant migration?",
        "top_k": 5,
    })
    assert ask.status_code == 200
    ans = ask.json()["data"]
    assert not ans["abstained"]
    assert len(ans["citations"]) >= 1
    assert "November" in ans["answer"]

    # Abstention on Info Not Found
    abst = client.post("/api/v1/qa/ask", json={
        **SCOPE,
        "question": "What was the underwater submarine telemetry frequency in Antarctica in 1983?",
        "top_k": 5,
    })
    assert abst.status_code == 200
    assert abst.json()["data"]["abstained"] is True

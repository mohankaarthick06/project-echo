"""End-to-end verification tests for the unified Project Echo FastAPI application."""

from __future__ import annotations

from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.discovery.providers import AdaptionExplanation
from app.discovery.schemas import HistoricalCandidate, Scope, SourceCitation
from app.discovery.service import DiscoveryUnavailable
from app.llm.adaption_client import AdaptionClientWrapper, LLMConfigurationError
from app.llm.service import LLMService as CentralizedLLMService
from app.services.memory_extraction import MemoryExtractionService
from app.schemas.memory import ChunkInput


@pytest.mark.parametrize("backend", ["qdrant", "faiss"])
def test_first_local_upload_and_semantic_search(tmp_path, make_pptx, backend):
    settings = Settings(
        _env_file=None, local_mode=True, local_data_dir=str(tmp_path),
        database_url=f"sqlite:///{(tmp_path / 'echo.db').as_posix()}",
        qdrant_url=":memory:", vector_backend=backend, embedding_backend="hash",
    )
    scope = {"organization_id": settings.default_org_id, "project_id": settings.default_project_id}
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/api/v1/documents/upload", data=scope,
            files={"file": ("decision.pptx", make_pptx("Transaction pooling fixed database timeouts."))},
        )
        assert response.status_code == 201
        document = response.json()["data"]
        assert document["ingestion"]["state"] == "indexed"
        rag = client.app.state.rag_container
        assert rag.embedding_service is client.app.state.ingestion.embeddings
        hits = rag.semantic_retriever.retrieve(query="database timeouts", **scope)
        assert hits[0].document_id == document["id"]
        assert rag.keyword_retriever.retrieve(query="timeouts", **scope)[0].document_id == document["id"]


def test_unified_openapi_routes_registered_without_conflicts(client) -> None:
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = set(openapi.json()["paths"].keys())

    expected_prefixes = (
        "/health",
        "/health/ready",
        "/api/v1/documents/upload",
        "/api/v1/enterprise/ingest",
        "/api/v1/retrieval/search",
        "/api/v1/qa/ask",
        "/api/v1/rag/query",
        "/api/v1/rag/health",
        "/api/v1/memory/extract",
        "/api/v1/relationships/extract",
        "/api/v1/conflicts",
        "/api/v1/discovery/search",
        "/api/v1/discovery/notifications",
    )
    for expected in expected_prefixes:
        assert expected in paths

    docs = client.get("/docs")
    assert docs.status_code == 200


def test_discovery_router_wired_with_dev_auth_and_requires_principal_in_non_local_mode(client) -> None:
    unauth = client.post(
        "/api/v1/discovery/search",
        json={"organization_id": "org_a", "project_id": "proj", "text": "PostgreSQL timeout"},
    )
    assert unauth.status_code == 401

    # With no live Qdrant server at localhost:6333, Member2Retrieval must fail closed (503)
    unavailable = client.post(
        "/api/v1/discovery/search",
        headers={"X-Principal-ID": "dev-tester"},
        json={"organization_id": "org_a", "project_id": "proj", "text": "PostgreSQL timeout"},
    )
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "retrieval_unavailable"

    # When hybrid_retriever is available and finds no matches, returns 200 empty recommendations
    original_retrieve = client.app.state.rag_container.hybrid_retriever.retrieve
    client.app.state.rag_container.hybrid_retriever.retrieve = lambda **_: []
    try:
        resp = client.post(
            "/api/v1/discovery/search",
            headers={"X-Principal-ID": "dev-tester"},
            json={"organization_id": "org_a", "project_id": "proj", "text": "PostgreSQL timeout"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["recommendations"] == []
    finally:
        client.app.state.rag_container.hybrid_retriever.retrieve = original_retrieve


def test_adaption_explanation_requires_credentials_and_uses_adaption(monkeypatch) -> None:
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    monkeypatch.delenv("ADAPTION_MODEL", raising=False)
    candidate = HistoricalCandidate(
        scope=Scope(organization_id="org_a", project_id="proj"),
        historical_issue="PostgreSQL schema lock caused timeouts.",
        documented_solution="Set lock_timeout and batch migrations.",
        citations=(
            SourceCitation(
                scope=Scope(organization_id="org_a", project_id="proj"),
                document_id="doc_1",
                chunk_id="chunk_1",
                source_name="postmortem.pdf",
                page_number=3,
            ),
        ),
    )

    unconfigured = CentralizedLLMService(
        settings=Settings(_env_file=None, ADAPTION_API_KEY="", ADAPTION_MODEL="")
    )
    explainer = AdaptionExplanation(llm_service=unconfigured)
    with pytest.raises(DiscoveryUnavailable) as exc_info:
        explainer.explain(candidate, frozenset({"postgresql", "lock"}))
    assert exc_info.value.code == "llm_not_configured"

    fake_sdk = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_: SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content="This postmortem describes the same PostgreSQL lock issue."
                            )
                        )
                    ]
                )
            )
        )
    )
    cfg = Settings(
        _env_file=None,
        ADAPTION_API_KEY="pt_test_mock",
        ADAPTION_MODEL="adaption-mock",
    )
    configured = CentralizedLLMService(
        client=AdaptionClientWrapper(settings=cfg, client_factory=lambda: fake_sdk),
        settings=cfg,
    )
    text = AdaptionExplanation(llm_service=configured).explain(
        candidate, frozenset({"postgresql", "lock"})
    )
    assert "PostgreSQL" in text


def test_memory_extraction_live_mode_uses_centralized_adaption(monkeypatch) -> None:
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    monkeypatch.delenv("ADAPTION_MODEL", raising=False)
    chunk = ChunkInput(
        chunk_id="c1",
        document_id="d1",
        organization_id="org_a",
        project_id="proj",
        content="The team decided to adopt Adaption for LLM inference.",
        page_number=1,
        source_name="decision.pdf",
    )

    svc = MemoryExtractionService()
    svc.settings = Settings(
        _env_file=None,
        mock_extraction=False,
        ADAPTION_API_KEY="",
        ADAPTION_MODEL="",
    )
    with pytest.raises(LLMConfigurationError):
        svc.extract_chunk(chunk)

    fake_sdk = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_: SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content='[{"memory_type":"decision","content":"Adopted Adaption for LLM inference.","confidence":0.92,"reasoning":"Explicitly stated","entities":[{"entity_type":"technology","name":"Adaption"}]}]'
                            )
                        )
                    ]
                )
            )
        )
    )
    cfg = Settings(
        _env_file=None,
        mock_extraction=False,
        ADAPTION_API_KEY="pt_test_mock",
        ADAPTION_MODEL="adaption-mock",
    )
    svc.settings = cfg
    svc._llm = CentralizedLLMService(
        client=AdaptionClientWrapper(settings=cfg, client_factory=lambda: fake_sdk),
        settings=cfg,
    )
    memories = svc.extract_chunk(chunk)
    assert len(memories) == 1
    assert memories[0].memory_type == "decision"
    assert memories[0].entities[0].name == "Adaption"

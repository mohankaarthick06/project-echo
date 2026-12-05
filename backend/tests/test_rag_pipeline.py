"""End-to-end tests for query rewriting, citation preservation, isolation, and FastAPI RAG endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.rag import RAGServiceContainer, get_rag_container
from app.config import Settings
from app.llm.service import LLMService
from app.main import create_app
from app.rag.chain import INSUFFICIENT_EVIDENCE_MESSAGE, RAGPipeline
from app.rag.conversation import InMemoryConversationStore
from app.rag.query_processor import QueryProcessor
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.interfaces import InMemoryChunkRepository, RetrievedChunk
from app.retrieval.keyword import BM25KeywordRetriever
from app.retrieval.reranker import BGECrossEncoderReranker
from app.schemas.rag import ConversationTurn, RAGQueryRequest


class _FakeLLMService(LLMService):
    def __init__(self, responses: list[str] | None = None) -> None:
        self._responses = list(responses or [])
        self.calls: list[dict] = []
        self._settings = Settings(
            _env_file=None,
            ADAPTION_API_KEY="pt_test_mock",
            ADAPTION_MODEL="adaption-mock",
        )

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def model_id(self) -> str:
        return "adaption-mock"

    def invoke_prompt(self, prompt, variables: dict, temperature: float = 0.1) -> str:
        self.calls.append({"prompt": prompt, "variables": variables})
        if self._responses:
            return self._responses.pop(0)
        return "The issue was resolved by introducing PgBouncer in transaction pooling mode [1]."


class _FakeEmbeddings:
    model_name = "sentence-transformers/all-MiniLM-L6-v2"
    dimension = 4

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


class _FakeSemanticRetriever:
    def __init__(self, repo: InMemoryChunkRepository) -> None:
        self._repo = repo

    def is_available(self) -> bool:
        return True

    def retrieve(self, query, organization_id, project_id, top_k=10, knowledge_types=None, document_ids=None):
        chunks = self._repo.list_chunks(organization_id, project_id, knowledge_types, document_ids)
        results = []
        for idx, c in enumerate(chunks[:top_k]):
            item = c.model_copy(deep=True)
            item.score = 0.9 - idx * 0.05
            item.retrieval_method = "semantic"
            results.append(item)
        return results


class _FakeReranker(BGECrossEncoderReranker):
    def __init__(self) -> None:
        super().__init__("BAAI/bge-reranker-v2-m3")

    def rerank(self, query: str, chunks: list[RetrievedChunk], top_k: int = 6) -> list[RetrievedChunk]:
        return chunks[:top_k]


def _build_pipeline(chunk_repo: InMemoryChunkRepository, llm_responses: list[str] | None = None):
    llm = _FakeLLMService(responses=llm_responses)
    embeddings = _FakeEmbeddings()
    semantic = _FakeSemanticRetriever(chunk_repo)
    keyword = BM25KeywordRetriever(chunk_repo)
    hybrid = HybridRetriever(semantic_retriever=semantic, keyword_retriever=keyword)
    store = InMemoryConversationStore()
    pipeline = RAGPipeline(
        llm_service=llm,
        embedding_provider=embeddings,
        hybrid_retriever=hybrid,
        reranker=_FakeReranker(),
        conversation_store=store,
        settings=Settings(
            _env_file=None,
            ADAPTION_API_KEY="pt_test_mock",
            ADAPTION_MODEL="adaption-mock",
        ),
    )
    return pipeline, llm, semantic


def test_query_processor_rewrites_ambiguous_and_expands_bounded() -> None:
    llm = _FakeLLMService(
        responses=[
            "What solution resolved the PostgreSQL connection pool issue in Q1?",
            "PgBouncer transaction pooling fix\nSQLAlchemy max_overflow connection pool",
        ]
    )
    processor = QueryProcessor(llm_service=llm, max_expansion_variants=2)
    history = [
        ConversationTurn(role="user", content="Tell me about the Q1 PostgreSQL outage."),
        ConversationTurn(role="assistant", content="Pool exhaustion occurred in Q1."),
    ]
    rewritten = processor.rewrite("How did they solve that issue?", history=history)
    assert "PostgreSQL" in rewritten

    variants = processor.expand(rewritten)
    assert len(variants) == 2


def test_rag_pipeline_citations_and_insufficient_evidence(chunk_repo: InMemoryChunkRepository) -> None:
    pipeline, llm, _ = _build_pipeline(
        chunk_repo,
        llm_responses=[
            "PgBouncer transaction pooling\nSQLAlchemy pool limit",
            "The team solved pool exhaustion using PgBouncer [1].",
        ],
    )
    resp = pipeline.run(
        RAGQueryRequest(
            query="How was PostgreSQL connection pool exhaustion resolved?",
            organization_id="org_alpha",
            project_id="proj_1",
            enable_query_rewriting=False,
        )
    )
    assert resp.insufficient_evidence is False
    assert "PgBouncer" in resp.answer
    assert len(resp.citations) > 0
    assert all(c.document_id and c.chunk_id and c.filename for c in resp.citations)

    # Query an empty project -> insufficient evidence without calling LLM to fabricate
    empty_resp = pipeline.run(
        RAGQueryRequest(
            query="What is the disaster recovery budget?",
            organization_id="org_alpha",
            project_id="proj_empty",
            enable_query_rewriting=False,
            enable_query_expansion=False,
        )
    )
    assert empty_resp.insufficient_evidence is True
    assert empty_resp.answer == INSUFFICIENT_EVIDENCE_MESSAGE
    assert empty_resp.citations == []


def test_fastapi_rag_endpoints_and_conversation_isolation(chunk_repo: InMemoryChunkRepository) -> None:
    pipeline, _, semantic = _build_pipeline(
        chunk_repo,
        llm_responses=[
            "PgBouncer pooling fix\nSQLAlchemy overflow limit",
            "PgBouncer resolved the issue [1].",
        ],
    )
    app = create_app()

    class _TestContainer(RAGServiceContainer):
        def __init__(self) -> None:
            self.settings = Settings(
                _env_file=None,
                ADAPTION_API_KEY="pt_test_mock",
                ADAPTION_MODEL="adaption-mock",
            )
            self.llm_service = pipeline._llm
            self.semantic_retriever = semantic
            self.pipeline = pipeline

    async def _override_container():
        return _TestContainer()

    app.dependency_overrides[get_rag_container] = _override_container
    client = TestClient(app)

    health = client.get("/api/v1/rag/health")
    assert health.status_code == 200
    assert health.json()["llm_provider"] == "adaption"
    assert health.json()["adaption_configured"] is True

    conv_resp = client.post(
        "/api/v1/rag/conversations",
        json={"organization_id": "org_alpha", "project_id": "proj_1", "title": "DB Triage"},
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["conversation_id"]

    rag_resp = client.post(
        "/api/v1/rag/query",
        json={
            "query": "How did we fix connection pool exhaustion?",
            "organization_id": "org_alpha",
            "project_id": "proj_1",
            "conversation_id": conv_id,
            "enable_query_rewriting": False,
        },
    )
    assert rag_resp.status_code == 200
    data = rag_resp.json()
    assert data["conversation_id"] == conv_id
    assert len(data["citations"]) >= 1

    # Cross-org / cross-project access to the same conversation must be blocked (403)
    forbidden = client.get(
        f"/api/v1/rag/conversations/{conv_id}",
        params={"organization_id": "org_beta", "project_id": "proj_1"},
    )
    assert forbidden.status_code == 403

    allowed = client.get(
        f"/api/v1/rag/conversations/{conv_id}",
        params={"organization_id": "org_alpha", "project_id": "proj_1"},
    )
    assert allowed.status_code == 200
    assert len(allowed.json()["turns"]) == 2


def test_attached_documents_limit_rag_evidence_to_indexed_documents_in_scope(
    chunk_repo: InMemoryChunkRepository,
) -> None:
    pipeline, llm, _ = _build_pipeline(chunk_repo)
    query = {
        "query": "How did we fix connection pool exhaustion?",
        "organization_id": "org_alpha",
        "project_id": "proj_1",
        "enable_query_rewriting": False,
        "enable_query_expansion": False,
        "enable_compression": False,
    }
    response = pipeline.run(RAGQueryRequest(**query, document_ids=["doc_002", "doc_901"]))
    assert {citation.document_id for citation in response.citations} == {"doc_002"}
    assert "doc_001" not in llm.calls[-1]["variables"]["context"]
    assert "doc_901" not in llm.calls[-1]["variables"]["context"]
    history = pipeline.conversation_store.get(response.conversation_id, "org_alpha", "proj_1")
    assert history.turns[0].document_ids == ["doc_002", "doc_901"]

    unavailable = pipeline.run(RAGQueryRequest(**query, document_ids=["doc_901"]))
    assert unavailable.insufficient_evidence
    assert unavailable.citations == []

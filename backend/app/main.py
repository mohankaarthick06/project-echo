"""Unified FastAPI application entrypoint for Project Echo."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api.documents import router as documents_router
from app.api.intelligence import router as intelligence_router
from app.api.memory import router as memory_router
from app.api.rag import RAGServiceContainer, router as rag_router
from app.api_v2 import router as v2_router
from app.config import Settings
from app.db import Base, make_sessions
from app.discovery.api import create_router as create_discovery_router
from app.discovery.dev_auth import DatabaseScopeAuthorization, dev_authenticate
from app.discovery.events import ProactiveDiscovery
from app.discovery.integration import (
    Member2Retrieval,
    Member3Memory,
    UploadedDocumentSources,
    verify_notification_sources,
)
from app.discovery.notifications import InMemoryNotificationStore
from app.discovery.postgres_notifications import PostgresNotificationStore
from app.discovery.providers import AdaptionExplanation, KeywordIssueUnderstanding
from app.discovery.service import DiscoveryService
from app.errors import AppError, register_exception_handlers
from app.evaluation.runner import EvaluationRunner
from app.models import Document, DocumentIngestion, MemoryRecord
from app.rag.embeddings import EmbeddingProvider
from app.schemas import ApiResponse, ErrorResponse, Health
from app.services.adaption_ai import AdaptionService
from app.services.audio import AudioTranscriptionService
from app.services.bm25 import BM25Service
from app.services.documents import DocumentService
from app.services.embedding import EmbeddingService
from app.services.enterprise import EnterpriseIngestionService
from app.services.ingestion import IngestionService
from app.services.llm import LLMService
from app.services.meeting_intelligence import MeetingIntelligenceService
from app.services.parsing import DocumentParser
from app.services.rag import RAGService
from app.services.retrieval import HybridRetrievalService
from app.services.text import TextChunker, TextCleaner
from app.services.vectors import LocalFaissVectorStore, QdrantService

logger = logging.getLogger(__name__)


def _wire_app_state(
    app: FastAPI,
    settings: Settings,
    ingestion: IngestionService,
    bm25: BM25Service,
) -> None:
    sessions = ingestion.documents.sessions
    embeddings = ingestion.embeddings
    vectors = ingestion.vectors
    chunker = ingestion.chunker

    qdrant_client = getattr(vectors, "client", None)
    rag_container = RAGServiceContainer(
        settings=settings,
        qdrant_client=qdrant_client,
        embedding_provider=embeddings if isinstance(embeddings, EmbeddingProvider) else None,
        local_vector_store=vectors if isinstance(vectors, LocalFaissVectorStore) else None,
    )
    llm = LLMService(settings, centralized_service=rag_container.llm_service)
    adaption = AdaptionService(settings, vectors)
    audio = AudioTranscriptionService(settings)
    enterprise = EnterpriseIngestionService(sessions, chunker, embeddings, vectors, bm25)
    retrieval = HybridRetrievalService(
        sessions, embeddings, vectors, bm25, hybrid_alpha=settings.hybrid_alpha
    )
    rag = RAGService(retrieval, llm)
    meetings = MeetingIntelligenceService(sessions, llm, enterprise)
    evaluator = EvaluationRunner(
        embeddings,
        enterprise,
        retrieval,
        rag,
        meetings,
        llm,
        data_dir=Path(settings.local_data_dir) / "subsets",
        reports_dir=Path(settings.local_data_dir) / "reports",
    )

    app.state.settings = settings
    app.state.sessions = sessions
    app.state.ingestion = ingestion
    app.state.bm25 = bm25
    app.state.rag_container = rag_container
    app.state.llm = llm
    app.state.adaption = adaption
    app.state.audio = audio
    app.state.enterprise = enterprise
    app.state.retrieval = retrieval
    app.state.rag = rag
    app.state.meetings = meetings
    app.state.evaluator = evaluator

    auth_provider = DatabaseScopeAuthorization(sessions)
    sources = UploadedDocumentSources(
        sessions=sessions,
        document_model=Document,
        ingestion_model=DocumentIngestion,
        parser=ingestion.parser,
        chunker=ingestion.chunker,
        can_read_document=auth_provider.can_read_document,
    )
    discovery_retrieval = Member2Retrieval(
        rag_container=rag_container,
        ingestion_collection=settings.qdrant_collection,
        sources=sources,
        memory=Member3Memory(sessions=sessions, memory_model=MemoryRecord),
    )
    is_postgres = sessions.kw["bind"].dialect.name == "postgresql"
    notification_store = (
        PostgresNotificationStore(sessions, Base.metadata)
        if is_postgres
        else InMemoryNotificationStore()
    )
    discovery_service = DiscoveryService(
        mode="real" if is_postgres else "fixture",
        retrieval=discovery_retrieval,
        authorization=auth_provider,
        understanding=KeywordIssueUnderstanding(),
        explanation=AdaptionExplanation(rag_container.llm_service),
    )
    proactive_discovery = ProactiveDiscovery(
        discovery_service,
        notification_store,
        verify_sources=(
            (lambda access, notice: verify_notification_sources(sources, access, notice))
            if is_postgres
            else None
        ),
    )
    app.state.proactive_discovery = proactive_discovery
    return proactive_discovery


def create_app(
    settings: Settings | None = None,
    *,
    ingestion: IngestionService | None = None,
) -> FastAPI:
    """Create and configure the unified Project Echo FastAPI application."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=settings.log_level.upper())
        bm25 = BM25Service()
        if ingestion is not None:
            ingestion.bm25 = bm25
            proactive = _wire_app_state(app, settings, ingestion, bm25)
            _discovery_holder["proactive"] = proactive
            yield
            return

        sessions = make_sessions(settings.resolved_database_url())
        try:
            vectors = QdrantService.from_settings(settings)
            embeddings = EmbeddingService(
                settings.embedding_model,
                settings.embedding_dimension,
                settings.embedding_batch_size,
                backend=settings.embedding_backend,
            )
            ing = IngestionService(
                DocumentService(sessions, settings.max_upload_bytes),
                DocumentParser(settings.max_office_uncompressed_bytes),
                TextChunker(settings.chunk_size, settings.chunk_overlap, TextCleaner()),
                embeddings,
                vectors,
                bm25=bm25,
            )
            proactive = _wire_app_state(app, settings, ing, bm25)
            if settings.local_mode:
                Base.metadata.create_all(sessions.kw["bind"])
                app.state.enterprise.ensure_scope(settings.default_org_id, settings.default_project_id)
            _discovery_holder["proactive"] = proactive
            try:
                yield
            finally:
                if hasattr(vectors, "client"):
                    vectors.client.close()
        finally:
            sessions.kw["bind"].dispose()

    _discovery_holder: dict[str, ProactiveDiscovery | None] = {"proactive": None}

    class _LazyProactiveProxy:
        @property
        def discovery(self):
            assert _discovery_holder["proactive"] is not None
            return _discovery_holder["proactive"].discovery

        def notification_page(self, *args, **kwargs):
            assert _discovery_holder["proactive"] is not None
            return _discovery_holder["proactive"].notification_page(*args, **kwargs)

        def get_notification(self, *args, **kwargs):
            assert _discovery_holder["proactive"] is not None
            return _discovery_holder["proactive"].get_notification(*args, **kwargs)

        def mark_read(self, *args, **kwargs):
            assert _discovery_holder["proactive"] is not None
            return _discovery_holder["proactive"].mark_read(*args, **kwargs)

    app = FastAPI(
        title="TRIVORA / Project Echo API",
        version=settings.APP_VERSION,
        description=(
            "Project Echo AI-Powered Organizational Memory System "
            "(Ingestion, Adaption RAG, Memory Graph & Discovery)"
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(documents_router)
    app.include_router(v2_router)
    app.include_router(rag_router, prefix=settings.API_V1_PREFIX)
    app.include_router(memory_router)
    app.include_router(intelligence_router)
    app.include_router(create_discovery_router(_LazyProactiveProxy(), dev_authenticate))

    @app.get("/health", tags=["health"])
    def live() -> ApiResponse[Health]:
        return ApiResponse(data=Health(status="ok"))

    @app.get("/health/ready", tags=["health"], responses={503: {"model": ErrorResponse}})
    def ready(request: Request) -> ApiResponse[Health]:
        service = request.app.state.ingestion
        try:
            with service.documents.sessions() as session:
                session.execute(select(DocumentIngestion.document_id).limit(1))
            service.vectors.ping()
        except Exception as exc:
            logger.warning("Readiness dependency check failed (%s)", type(exc).__name__)
            raise AppError(
                503, "not_ready", "The database schema or Qdrant is unavailable."
            ) from exc
        return ApiResponse(data=Health(status="ready"))

    return app


app = create_app()

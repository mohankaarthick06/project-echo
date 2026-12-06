"""FastAPI endpoints for RAG query execution, conversation management, and health checks."""

from __future__ import annotations

from functools import lru_cache
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.config import Settings, get_settings
from app.llm.adaption_client import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceError,
    LLMTimeoutError,
)
from app.llm.service import get_llm_service
from app.rag.chain import RAGPipeline
from app.rag.conversation import (
    ConversationAccessError,
    ConversationNotFoundError,
    InMemoryConversationStore,
)
from app.rag.embeddings import EmbeddingProvider, get_embedding_service
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.keyword import BM25KeywordRetriever
from app.retrieval.reranker import get_reranker
from app.retrieval.semantic import (
    LocalVectorRetriever,
    QdrantChunkRepository,
    QdrantSemanticRetriever,
    RetrievalBackendError,
)
from app.schemas.rag import (
    ConversationCreateRequest,
    ConversationResponse,
    RAGHealthResponse,
    RAGQueryRequest,
    RAGQueryResponse,
)

router = APIRouter(prefix="/rag", tags=["RAG"])


class RAGServiceContainer:
    """Wires shared singletons for the RAG API router."""

    def __init__(
        self,
        settings: Settings | None = None,
        qdrant_client: Any = None,
        embedding_provider: EmbeddingProvider | None = None,
        local_vector_store=None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm_service = get_llm_service(self.settings)
        self.embedding_service = embedding_provider or get_embedding_service(self.settings)
        if local_vector_store is None:
            self.semantic_retriever = QdrantSemanticRetriever(
                embedding_provider=self.embedding_service, client=qdrant_client, settings=self.settings,
            )
            self.chunk_repository = QdrantChunkRepository(client=qdrant_client, settings=self.settings)
        else:
            self.semantic_retriever = LocalVectorRetriever(local_vector_store, self.embedding_service)
            self.chunk_repository = self.semantic_retriever
        self.keyword_retriever = BM25KeywordRetriever(
            chunk_repository=self.chunk_repository
        )
        self.hybrid_retriever = HybridRetriever(
            semantic_retriever=self.semantic_retriever,
            keyword_retriever=self.keyword_retriever,
        )
        self.reranker = get_reranker(self.settings)
        self.conversation_store = InMemoryConversationStore()
        self.pipeline = RAGPipeline(
            llm_service=self.llm_service,
            embedding_provider=self.embedding_service,
            hybrid_retriever=self.hybrid_retriever,
            reranker=self.reranker,
            conversation_store=self.conversation_store,
            settings=self.settings,
        )


@lru_cache(maxsize=1)
def _cached_rag_container() -> RAGServiceContainer:
    return RAGServiceContainer()


async def get_rag_container(request: Request) -> RAGServiceContainer:
    """Return app-wired RAGServiceContainer or cached fallback instance."""
    existing = getattr(request.app.state, "rag_container", None)
    if existing is not None:
        return existing
    return _cached_rag_container()


@router.post(
    "/query",
    response_model=RAGQueryResponse,
    summary="Execute grounded RAG query",
    description="Retrieve organization- and project-scoped context and generate a grounded answer with Adaption.",
)
def query_rag(
    payload: RAGQueryRequest,
    container: RAGServiceContainer = Depends(get_rag_container),
) -> RAGQueryResponse:
    """Run Phase 3/4 RAG pipeline and return grounded answer with citations."""
    try:
        return container.pipeline.run(payload)
    except ConversationAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except LLMTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc)
        ) from exc
    except LLMRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    except (LLMServiceError, RetrievalBackendError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create RAG conversation",
)
async def create_conversation(
    payload: ConversationCreateRequest,
    container: RAGServiceContainer = Depends(get_rag_container),
) -> ConversationResponse:
    """Create a new conversation scoped to organization_id and project_id."""
    try:
        return container.pipeline.conversation_store.create(
            organization_id=payload.organization_id,
            project_id=payload.project_id,
            title=payload.title,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
    summary="Get conversation history",
)
async def get_conversation(
    conversation_id: str,
    organization_id: str = Query(..., min_length=1),
    project_id: str = Query(..., min_length=1),
    container: RAGServiceContainer = Depends(get_rag_container),
) -> ConversationResponse:
    """Retrieve a conversation only when organization_id and project_id match."""
    try:
        return container.pipeline.conversation_store.get(
            conversation_id=conversation_id,
            organization_id=organization_id,
            project_id=project_id,
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConversationAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/health",
    response_model=RAGHealthResponse,
    summary="RAG subsystem health check",
)
async def rag_health(
    container: RAGServiceContainer = Depends(get_rag_container),
) -> RAGHealthResponse:
    """Report Adaption configuration, embedding/reranker settings, and Qdrant availability."""
    vector_ok = container.semantic_retriever.is_available()
    local_vectors = isinstance(container.semantic_retriever, LocalVectorRetriever)
    adaption_ok = container.llm_service.is_configured
    overall = "ok" if (vector_ok and adaption_ok) else "degraded"
    return RAGHealthResponse(
        status=overall,
        llm_provider="adaption",
        adaption_configured=adaption_ok,
        adaption_model=container.llm_service.model_id or None,
        embedding_model=container.settings.EMBEDDING_MODEL,
        embedding_dimension=container.settings.EMBEDDING_DIMENSION,
        reranker_model=container.settings.RERANKER_MODEL,
        qdrant_available=vector_ok and not local_vectors,
        details={
            "qdrant_collection": container.settings.QDRANT_COLLECTION,
            "vector_backend": "faiss" if local_vectors else "qdrant",
            "vector_available": vector_ok,
            "hybrid_rrf": True,
        },
    )

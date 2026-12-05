"""Pydantic request and response schemas for RAG and conversation endpoints."""

from datetime import datetime, timezone
from typing import Annotated, Any, Literal
from pydantic import BaseModel, Field

DocumentId = Annotated[str, Field(min_length=1, max_length=128)]


class Citation(BaseModel):
    """Provenance citation linking an answer statement to a source chunk."""

    document_id: str
    chunk_id: str
    filename: str
    page_number: int | None = None
    source_location: str | None = None
    excerpt: str | None = None
    score: float | None = None


class RAGQueryRequest(BaseModel):
    """Input payload for POST /api/v1/rag/query."""

    query: str = Field(..., min_length=1, max_length=4000)
    organization_id: str = Field(..., min_length=1)
    project_id: str = Field(..., min_length=1)
    conversation_id: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=50)
    knowledge_types: list[str] | None = None
    document_ids: list[DocumentId] = Field(default_factory=list, max_length=10)
    enable_query_rewriting: bool | None = None
    enable_query_expansion: bool | None = None
    enable_reranking: bool | None = None
    enable_mmr: bool | None = None
    enable_compression: bool | None = None


class RAGQueryResponse(BaseModel):
    """Output payload for POST /api/v1/rag/query."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    conversation_id: str
    insufficient_evidence: bool = False
    rewritten_query: str | None = None
    expanded_queries: list[str] = Field(default_factory=list)
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationCreateRequest(BaseModel):
    """Input payload for POST /api/v1/rag/conversations."""

    organization_id: str = Field(..., min_length=1)
    project_id: str = Field(..., min_length=1)
    title: str | None = Field(default=None, max_length=200)


class ConversationTurn(BaseModel):
    """A single user or assistant turn in a conversation."""

    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation] = Field(default_factory=list)
    document_ids: list[DocumentId] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationResponse(BaseModel):
    """Conversation metadata and turn history."""

    conversation_id: str
    organization_id: str
    project_id: str
    title: str | None = None
    turns: list[ConversationTurn] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RAGHealthResponse(BaseModel):
    """Health and readiness status for the RAG subsystem."""

    status: Literal["ok", "degraded"]
    llm_provider: str = "adaption"
    adaption_configured: bool
    adaption_model: str | None = None
    embedding_model: str
    embedding_dimension: int
    reranker_model: str
    qdrant_available: bool
    details: dict[str, Any] = Field(default_factory=dict)

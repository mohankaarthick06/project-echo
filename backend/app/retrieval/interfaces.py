"""Shared retrieval contracts, chunk models, and fallback repository interfaces."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable
from pydantic import BaseModel, Field, model_validator

from app.schemas.rag import Citation


class RetrievedChunk(BaseModel):
    """Standardized retrieved document chunk preserving full provenance metadata."""

    chunk_id: str
    document_id: str
    organization_id: str
    project_id: str
    content: str
    filename: str = ""
    source_name: str | None = None
    page_number: int | None = None
    source_location: str | None = None
    knowledge_type: str | None = None
    score: float = 0.0
    retrieval_method: str = "unknown"
    excerpt: str | None = None
    embedding: list[float] | None = Field(default=None, exclude=True)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _sync_filename_and_source_name(self) -> "RetrievedChunk":
        """Align Member 1's `source_name` contract field with `filename`."""
        if not self.filename and self.source_name:
            self.filename = self.source_name
        elif not self.source_name and self.filename:
            self.source_name = self.filename
        if not self.filename:
            self.filename = "unknown_source"
        return self

    def to_citation(self, max_excerpt_chars: int = 240) -> Citation:
        """Convert this chunk into a schema-compliant Citation preserving attribution."""
        raw_excerpt = self.excerpt if self.excerpt is not None else self.content
        excerpt = raw_excerpt.strip()
        if len(excerpt) > max_excerpt_chars:
            excerpt = excerpt[: max_excerpt_chars - 3].rstrip() + "..."
        return Citation(
            document_id=self.document_id,
            chunk_id=self.chunk_id,
            filename=self.filename,
            page_number=self.page_number,
            source_location=self.source_location,
            excerpt=excerpt or None,
            score=round(float(self.score), 6),
        )


@runtime_checkable
class ChunkRepositoryProtocol(Protocol):
    """Interface for fetching access-filtered chunks (Qdrant payload scroll or mock)."""

    def list_chunks(
        self,
        organization_id: str,
        project_id: str,
        knowledge_types: list[str] | None = None,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Return chunks belonging strictly to the given organization and project."""
        ...


@runtime_checkable
class RetrieverProtocol(Protocol):
    """Common interface implemented by semantic, keyword, and hybrid retrievers."""

    def retrieve(
        self,
        query: str,
        organization_id: str,
        project_id: str,
        top_k: int = 10,
        knowledge_types: list[str] | None = None,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve ranked chunks scoped to organization_id and project_id."""
        ...


class InMemoryChunkRepository:
    """In-memory ChunkRepositoryProtocol implementation for tests and pre-integration fallback."""

    def __init__(self, chunks: list[RetrievedChunk] | None = None) -> None:
        self._chunks: list[RetrievedChunk] = list(chunks or [])

    def add_chunks(self, chunks: list[RetrievedChunk]) -> None:
        """Append chunks to the repository."""
        self._chunks.extend(chunks)

    def list_chunks(
        self,
        organization_id: str,
        project_id: str,
        knowledge_types: list[str] | None = None,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Return chunks strictly matching organization_id, project_id, and optional types."""
        allowed_types = set(knowledge_types) if knowledge_types else None
        results: list[RetrievedChunk] = []
        for chunk in self._chunks:
            if chunk.organization_id != organization_id or chunk.project_id != project_id:
                continue
            if allowed_types is not None and chunk.knowledge_type not in allowed_types:
                continue
            if document_ids and chunk.document_id not in document_ids:
                continue
            results.append(chunk.model_copy(deep=True))
        return results

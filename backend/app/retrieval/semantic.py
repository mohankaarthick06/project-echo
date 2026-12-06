"""Qdrant dense semantic retrieval and payload-filtered chunk repository."""

from __future__ import annotations

import logging
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qdrant_models

from app.config import Settings, get_settings
from app.rag.embeddings import EmbeddingProvider
from app.retrieval.interfaces import ChunkRepositoryProtocol, RetrievedChunk

logger = logging.getLogger(__name__)


class RetrievalBackendError(RuntimeError):
    """Raised when the vector database backend cannot be reached or fails."""


class LocalVectorRetriever:
    """Use the local ingestion index for both dense queries and the BM25 corpus."""

    def __init__(self, store, embeddings: EmbeddingProvider):
        self.store = store
        self.embeddings = embeddings

    def is_available(self):
        self.store.ping()
        return True

    def retrieve(self, query, organization_id, project_id, top_k=10, knowledge_types=None, document_ids=None):
        if not query.strip() or top_k <= 0:
            return []
        vector = self.embeddings.embed_query(query)
        matches = []
        for document_id in dict.fromkeys(document_ids or [None]):
            matches.extend(self.store.search(
                organization_id, project_id, vector, document_id=document_id,
                knowledge_types=knowledge_types, limit=top_k,
            ))
        matches.sort(key=lambda match: match.score, reverse=True)
        return [
            RetrievedChunk(**match.chunk.model_dump(), score=match.score,
                           retrieval_method="semantic", metadata={"indexed": True})
            for match in matches[:top_k]
        ]

    def list_chunks(self, organization_id, project_id, knowledge_types=None, document_ids=None):
        chunks = []
        for document_id in dict.fromkeys(document_ids or [None]):
            offset = None
            while True:
                page, offset = self.store.list_chunks(
                    organization_id, project_id, document_id=document_id,
                    knowledge_types=knowledge_types, offset=offset,
                )
                chunks.extend(RetrievedChunk(**chunk.model_dump(), metadata={"indexed": True}) for chunk in page)
                if offset is None:
                    break
        return chunks


def build_access_filter(
    organization_id: str,
    project_id: str,
    knowledge_types: list[str] | None = None,
    document_ids: list[str] | None = None,
) -> qdrant_models.Filter:
    """Build mandatory Qdrant metadata filter enforcing org, project, and indexed=True isolation."""
    must_conditions: list[qdrant_models.Condition] = [
        qdrant_models.FieldCondition(
            key="organization_id",
            match=qdrant_models.MatchValue(value=organization_id),
        ),
        qdrant_models.FieldCondition(
            key="project_id",
            match=qdrant_models.MatchValue(value=project_id),
        ),
        qdrant_models.FieldCondition(
            key="indexed",
            match=qdrant_models.MatchValue(value=True),
        ),
    ]
    if knowledge_types:
        must_conditions.append(
            qdrant_models.FieldCondition(
                key="knowledge_type",
                match=qdrant_models.MatchAny(any=knowledge_types),
            )
        )
    if document_ids:
        must_conditions.append(
            qdrant_models.FieldCondition(
                key="document_id",
                match=qdrant_models.MatchAny(any=document_ids),
            )
        )
    return qdrant_models.Filter(must=must_conditions)


def _payload_to_chunk(
    payload: dict[str, Any],
    point_id: Any,
    score: float,
    retrieval_method: str,
) -> RetrievedChunk:
    """Map Qdrant payload fields (preserving `indexed` and Member 1 contract keys) to RetrievedChunk."""
    filename = payload.get("filename") or payload.get("source_name") or "unknown_source"
    extra_metadata = {
        k: v
        for k, v in payload.items()
        if k
        not in {
            "chunk_id",
            "document_id",
            "organization_id",
            "project_id",
            "content",
            "filename",
            "source_name",
            "page_number",
            "source_location",
            "knowledge_type",
        }
    }
    return RetrievedChunk(
        chunk_id=str(payload.get("chunk_id") or point_id),
        document_id=str(payload.get("document_id") or "unknown_doc"),
        organization_id=str(payload.get("organization_id") or ""),
        project_id=str(payload.get("project_id") or ""),
        content=str(payload.get("content") or ""),
        filename=str(filename),
        source_name=str(payload.get("source_name") or filename),
        page_number=payload.get("page_number"),
        source_location=payload.get("source_location"),
        knowledge_type=payload.get("knowledge_type"),
        score=float(score),
        retrieval_method=retrieval_method,
        metadata=extra_metadata,
    )


def _create_qdrant_client(url: str, api_key: str | None) -> QdrantClient:
    if url.startswith("local://"):
        return QdrantClient(path=url[len("local://") :])
    return QdrantClient(url=url, api_key=api_key, timeout=10.0)


class QdrantSemanticRetriever:
    """Dense semantic retriever querying Qdrant (`echo_chunks`) with org/project/indexed filters."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        client: QdrantClient | None = None,
        collection_name: str | None = None,
        settings: Settings | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self._embeddings = embedding_provider
        self._collection = collection_name or cfg.QDRANT_COLLECTION
        self._client = client
        self._qdrant_url = cfg.QDRANT_URL
        self._qdrant_api_key = cfg.QDRANT_API_KEY

    def _get_client(self) -> QdrantClient:
        if self._client is None:
            self._client = _create_qdrant_client(
                self._qdrant_url, self._qdrant_api_key
            )
        return self._client

    def is_available(self) -> bool:
        """Return True if Qdrant is reachable and responsive."""
        try:
            client = self._get_client()
            client.get_collections()
            return True
        except Exception as exc:
            logger.warning("Qdrant health check failed: %s", type(exc).__name__)
            return False

    def retrieve(
        self,
        query: str,
        organization_id: str,
        project_id: str,
        top_k: int = 10,
        knowledge_types: list[str] | None = None,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Embed the query and search Qdrant scoped strictly to org, project, and indexed=True."""
        if not query or not query.strip() or top_k <= 0:
            return []
        if not organization_id or not project_id:
            raise ValueError("organization_id and project_id are required for retrieval.")

        query_vector = self._embeddings.embed_query(query)
        qdrant_filter = build_access_filter(
            organization_id=organization_id,
            project_id=project_id,
            knowledge_types=knowledge_types,
            document_ids=document_ids,
        )

        client = self._get_client()
        try:
            if hasattr(client, "query_points"):
                response = client.query_points(
                    collection_name=self._collection,
                    query=query_vector,
                    query_filter=qdrant_filter,
                    limit=top_k,
                    with_payload=True,
                )
                points = getattr(response, "points", response)
            else:
                points = client.search(
                    collection_name=self._collection,
                    query_vector=query_vector,
                    query_filter=qdrant_filter,
                    limit=top_k,
                    with_payload=True,
                )
        except Exception as exc:
            raise RetrievalBackendError(
                f"Qdrant semantic search failed: {type(exc).__name__}"
            ) from exc

        results: list[RetrievedChunk] = []
        for point in points:
            payload = dict(getattr(point, "payload", None) or {})
            chunk = _payload_to_chunk(
                payload=payload,
                point_id=getattr(point, "id", ""),
                score=float(getattr(point, "score", 0.0)),
                retrieval_method="semantic",
            )
            # Enforce strict tenant isolation and published status
            if (
                chunk.organization_id == organization_id
                and chunk.project_id == project_id
                and chunk.metadata.get("indexed") is True
                and (not document_ids or chunk.document_id in document_ids)
            ):
                results.append(chunk)
        return results


class QdrantChunkRepository(ChunkRepositoryProtocol):
    """Scrolls published org/project-scoped chunks from Qdrant for BM25 keyword retrieval."""

    def __init__(
        self,
        client: QdrantClient | None = None,
        collection_name: str | None = None,
        settings: Settings | None = None,
        max_chunks: int = 1000,
    ) -> None:
        cfg = settings or get_settings()
        self._client = client
        self._collection = collection_name or cfg.QDRANT_COLLECTION
        self._qdrant_url = cfg.QDRANT_URL
        self._qdrant_api_key = cfg.QDRANT_API_KEY
        self._max_chunks = max_chunks

    def _get_client(self) -> QdrantClient:
        if self._client is None:
            self._client = _create_qdrant_client(
                self._qdrant_url, self._qdrant_api_key
            )
        return self._client

    def list_chunks(
        self,
        organization_id: str,
        project_id: str,
        knowledge_types: list[str] | None = None,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Fetch scoped, published (`indexed=True`) chunks from Qdrant."""
        qdrant_filter = build_access_filter(
            organization_id=organization_id,
            project_id=project_id,
            knowledge_types=knowledge_types,
            document_ids=document_ids,
        )
        client = self._get_client()
        try:
            records, _ = client.scroll(
                collection_name=self._collection,
                scroll_filter=qdrant_filter,
                limit=self._max_chunks,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as exc:
            raise RetrievalBackendError(
                f"Qdrant chunk scroll failed: {type(exc).__name__}"
            ) from exc

        chunks: list[RetrievedChunk] = []
        for record in records:
            payload = dict(getattr(record, "payload", None) or {})
            chunk = _payload_to_chunk(
                payload=payload,
                point_id=getattr(record, "id", ""),
                score=0.0,
                retrieval_method="qdrant_scroll",
            )
            if (
                chunk.organization_id == organization_id
                and chunk.project_id == project_id
                and chunk.metadata.get("indexed") is True
                and (not document_ids or chunk.document_id in document_ids)
            ):
                chunks.append(chunk)
        return chunks

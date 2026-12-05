from hashlib import sha256
from itertools import batched
import json
import logging
import unicodedata
from uuid import uuid4

from sqlalchemy import select

from app.db import utcnow
from app.errors import AppError
from app.models import (
    Document, DocumentIngestion, DocumentMetadata, IngestionState, Organization, Project,
)
from app.schemas import (
    Chunk, EnterpriseDocumentIn, EnterpriseIngestItemResult, EnterpriseIngestResponse,
)
from app.services.bm25 import BM25Service
from app.services.embedding import EmbeddingService
from app.services.parsing import TextSection
from app.services.text import TextChunker

logger = logging.getLogger(__name__)


def _format_enterprise_text(doc: EnterpriseDocumentIn) -> str:
    header_parts: list[str] = []
    if doc.title:
        header_parts.append(f"Title: {doc.title}")
    header_parts.append(f"Source Type: {doc.source_type} ({doc.knowledge_type})")
    if doc.author:
        header_parts.append(f"Author: {doc.author}")
    if doc.channel_or_thread:
        header_parts.append(f"Channel/Thread: {doc.channel_or_thread}")
    if doc.timestamp:
        header_parts.append(f"Timestamp: {doc.timestamp}")
    if doc.references:
        header_parts.append(f"References: {', '.join(doc.references[:10])}")
    header = "\n".join(header_parts)
    return f"{header}\n\n{doc.content}".strip()


class EnterpriseIngestionService:
    """Ingests structured enterprise artifacts (emails, Slack, tickets, docs, meetings, KB)."""

    def __init__(self, sessions, chunker: TextChunker, embeddings: EmbeddingService,
                 vectors, bm25: BM25Service):
        self.sessions = sessions
        self.chunker = chunker
        self.embeddings = embeddings
        self.vectors = vectors
        self.bm25 = bm25

    def ensure_scope(self, organization_id: str, project_id: str) -> None:
        with self.sessions.begin() as session:
            if session.get(Organization, organization_id) is None:
                session.add(Organization(id=organization_id, name=organization_id))
                session.flush()
            if session.get(Project, (organization_id, project_id)) is None:
                session.add(Project(organization_id=organization_id, id=project_id, name=project_id))

    def ingest_batch(self, organization_id: str, project_id: str,
                     documents: list[EnterpriseDocumentIn], *,
                     auto_provision_scope: bool = True) -> EnterpriseIngestResponse:
        if auto_provision_scope:
            self.ensure_scope(organization_id, project_id)

        results: list[EnterpriseIngestItemResult] = []
        pending_chunks: list[tuple[str, list[Chunk]]] = []
        ingested_count = 0
        existing_count = 0

        with self.sessions.begin() as session:
            project = session.get(Project, (organization_id, project_id))
            if project is None:
                raise AppError(404, "project_not_found", "Project not found in this organization.")

            for item in documents:
                formatted = _format_enterprise_text(item)
                if not formatted.strip():
                    continue
                source_name = item.source_name or (
                    f"{item.external_doc_id}.txt" if item.external_doc_id else f"{item.source_type}_{uuid4().hex[:8]}.txt"
                )
                source_name = unicodedata.normalize("NFC", source_name)[:255]
                key_basis = item.external_doc_id or source_name
                source_key = sha256(unicodedata.normalize("NFC", key_basis.casefold()).encode()).hexdigest()
                source_bytes = formatted.encode("utf-8")
                checksum = sha256(source_bytes).hexdigest()

                existing = session.scalar(
                    select(Document)
                    .join(Document.ingestion)
                    .where(
                        Document.organization_id == organization_id,
                        Document.project_id == project_id,
                        Document.source_key == source_key,
                        Document.content_sha256 == checksum,
                        DocumentIngestion.state == IngestionState.INDEXED,
                    )
                    .order_by(Document.version.desc())
                    .limit(1)
                )
                if existing is not None:
                    existing_count += 1
                    results.append(EnterpriseIngestItemResult(
                        document_id=existing.id,
                        external_doc_id=item.external_doc_id,
                        source_name=existing.source_name,
                        knowledge_type=existing.knowledge_type,
                        chunk_count=existing.ingestion.chunk_count,
                        created=False,
                    ))
                    continue

                previous = session.scalar(
                    select(Document)
                    .where(
                        Document.organization_id == organization_id,
                        Document.project_id == project_id,
                        Document.source_key == source_key,
                    )
                    .order_by(Document.version.desc())
                    .limit(1)
                )
                now = utcnow()
                doc_id = str(uuid4())
                doc = Document(
                    id=doc_id,
                    organization_id=organization_id,
                    project_id=project_id,
                    source_name=source_name,
                    source_key=source_key,
                    file_type="json",
                    size_bytes=len(source_bytes),
                    source_bytes=source_bytes,
                    content_sha256=checksum,
                    knowledge_type=item.knowledge_type,
                    version=previous.version + 1 if previous else 1,
                    prior_version_id=previous.id if previous else None,
                    ingestion=DocumentIngestion(
                        state=IngestionState.PROCESSING,
                        operation_id=str(uuid4()),
                        started_at=now,
                    ),
                    meta=DocumentMetadata(
                        document_id=doc_id,
                        external_doc_id=item.external_doc_id,
                        source_type=item.source_type,
                        title=item.title[:512],
                        author=item.author[:255] if item.author else None,
                        channel_or_thread=item.channel_or_thread[:255] if item.channel_or_thread else None,
                        timestamp=item.timestamp[:64] if item.timestamp else None,
                        references_json=json.dumps(item.references),
                        metadata_json=json.dumps(item.metadata),
                    ),
                )
                session.add(doc)
                chunks = list(self.chunker.chunks(doc, [TextSection(formatted, None)]))
                if not chunks:
                    doc.ingestion.state = IngestionState.FAILED
                    doc.ingestion.error_code = "empty_document"
                    doc.ingestion.error_message = "No extractable text after cleaning."
                    doc.ingestion.finished_at = utcnow()
                    continue
                pending_chunks.append((doc_id, chunks))
                ingested_count += 1
                results.append(EnterpriseIngestItemResult(
                    document_id=doc_id,
                    external_doc_id=item.external_doc_id,
                    source_name=source_name,
                    knowledge_type=item.knowledge_type,
                    chunk_count=len(chunks),
                    created=True,
                ))

        if pending_chunks:
            all_chunks = [c for _, doc_chunks in pending_chunks for c in doc_chunks]
            for batch in batched(all_chunks, self.embeddings.batch_size):
                vectors = self.embeddings.embed([c.content for c in batch])
                self.vectors.stage_chunks(batch, vectors)
            for doc_id, _ in pending_chunks:
                self.vectors.publish_document(organization_id, project_id, doc_id)
            self.bm25.add_chunks(all_chunks)

            finished = utcnow()
            doc_ids = {doc_id: len(doc_chunks) for doc_id, doc_chunks in pending_chunks}
            with self.sessions.begin() as session:
                for doc_id, count in doc_ids.items():
                    ing = session.get(DocumentIngestion, doc_id)
                    if ing is not None:
                        ing.state = IngestionState.INDEXED
                        ing.chunk_count = count
                        ing.finished_at = finished

        total_chunks = sum(r.chunk_count for r in results)
        return EnterpriseIngestResponse(
            ingested_count=ingested_count,
            existing_count=existing_count,
            total_chunks=total_chunks,
            items=results,
        )

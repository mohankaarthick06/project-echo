import logging
from itertools import batched
from uuid import uuid4

from app.db import utcnow
from app.errors import AppError
from app.models import DocumentIngestion, IngestionState
from app.schemas import DocumentOut
from app.services.documents import DocumentService
from app.services.embedding import EmbeddingService
from app.services.parsing import DocumentParser, SUPPORTED_TYPES
from app.services.text import TextChunker
from app.services.vectors import QdrantService


logger = logging.getLogger(__name__)


class IngestionService:
    def __init__(self, documents: DocumentService, parser: DocumentParser, chunker: TextChunker,
                 embeddings: EmbeddingService, vectors: QdrantService, bm25=None):
        self.documents = documents
        self.parser = parser
        self.chunker = chunker
        self.embeddings = embeddings
        self.vectors = vectors
        self.bm25 = bm25

    def upload(self, organization_id: str, project_id: str, filename: str,
               knowledge_type: str, source: bytes) -> tuple[DocumentOut, bool]:
        document, operation_id = self.documents.register_upload(
            organization_id, project_id, filename, knowledge_type, source,
        )
        if operation_id is None:
            return document, False
        return self._index(organization_id, project_id, document.id, operation_id), True

    def reindex(self, organization_id: str, project_id: str, document_id: str) -> DocumentOut:
        scope = organization_id, project_id, document_id
        with self.documents.sessions.begin() as session:
            document = self.documents.require(session, *scope, lock=True)
            if document.ingestion.state == IngestionState.DELETING:
                raise AppError(409, "document_deleting", "Deletion is in progress for this document.")
            if document.file_type not in SUPPORTED_TYPES:
                raise AppError(409, "reindex_unsupported", "This document uses a different ingestion pipeline.")
            status = document.ingestion
            previous_count = status.chunk_count if status.state == IngestionState.INDEXED else 0
            operation_id = self._start(status, IngestionState.PROCESSING)
        return self._index(*scope, operation_id, previous_count=previous_count)

    def delete(self, organization_id: str, project_id: str, document_id: str) -> None:
        scope = organization_id, project_id, document_id
        with self.documents.sessions.begin() as session:
            document = self.documents.require(session, *scope, lock=True, include_deleted=True)
            if document.ingestion.state == IngestionState.DELETED:
                return
            if document.ingestion.state != IngestionState.DELETING:
                self._start(document.ingestion, IngestionState.DELETING)

        failure = None
        with self.documents.sessions.begin() as session:
            document = self.documents.require(session, *scope, lock=True, include_deleted=True)
            if document.ingestion.state == IngestionState.DELETED:
                return
            try:
                self.vectors.delete_document(*scope)
                if self.bm25 is not None:
                    self.bm25.remove_document(*scope)
            except Exception:
                logger.exception("Qdrant deletion failed for document %s", document_id)
                failure = AppError(503, "deletion_failed", "Vector deletion failed. Retry the delete request.")
                document.ingestion.error_code = failure.code
                document.ingestion.error_message = str(failure)
            else:
                document.source_bytes = None
                document.ingestion.state = IngestionState.DELETED
                document.ingestion.finished_at = utcnow()
                document.ingestion.error_code = None
                document.ingestion.error_message = None
        if failure:
            raise failure

    def _index(self, organization_id: str, project_id: str, document_id: str, operation_id: str,
               *, previous_count: int = 0) -> DocumentOut:
        scope = organization_id, project_id, document_id
        failure = None
        with self.documents.sessions.begin() as session:
            document = self.documents.require(session, *scope, lock=True)
            status = document.ingestion
            if status.operation_id != operation_id or status.state != IngestionState.PROCESSING:
                raise AppError(409, "operation_superseded", "A newer operation has replaced this ingestion attempt.")
            index_changed = False
            try:
                sections = self.parser.parse(document.file_type, document.source_bytes)
                batches = batched(self.chunker.chunks(document, sections), self.embeddings.batch_size)
                first = next(batches, ())
                if not first:
                    raise AppError(422, "empty_document", "The document contains no extractable text after cleaning.")
                first_vectors = self.embeddings.embed([chunk.content for chunk in first])
                self.vectors.ensure_collection()
                index_changed = True
                self.vectors.delete_document(*scope)
                if self.bm25 is not None:
                    self.bm25.remove_document(*scope)
                self.vectors.stage_chunks(first, first_vectors)
                published_chunks = list(first) if self.bm25 is not None else []
                count = len(first)
                for batch in batches:
                    vectors = self.embeddings.embed([chunk.content for chunk in batch])
                    self.vectors.stage_chunks(batch, vectors)
                    if self.bm25 is not None:
                        published_chunks.extend(batch)
                    count += len(batch)
                self.vectors.publish_document(*scope)
                if self.bm25 is not None and published_chunks:
                    self.bm25.add_chunks(published_chunks)
            except Exception as exc:
                failure = exc if isinstance(exc, AppError) else AppError(
                    503, "indexing_failed", "The document could not be indexed. Check dependencies and reindex.",
                )
                if not isinstance(exc, AppError):
                    logger.exception("Indexing failed for document %s", document_id)
                if index_changed:
                    try:
                        self.vectors.delete_document(*scope)
                    except Exception:
                        logger.exception("Index cleanup failed for document %s", document_id)
                    if self.bm25 is not None:
                        try:
                            self.bm25.remove_document(*scope)
                        except Exception:
                            logger.exception("Keyword index cleanup failed for document %s", document_id)
                if previous_count and not index_changed:
                    status.state = IngestionState.INDEXED
                    status.chunk_count = previous_count
                else:
                    status.state = IngestionState.FAILED
                status.error_code = failure.code
                status.error_message = str(failure)
            else:
                status.state = IngestionState.INDEXED
                status.chunk_count = count
            status.finished_at = utcnow()
            session.flush()
            result = DocumentOut.model_validate(document)

        if failure:
            raise AppError(failure.status, failure.code, str(failure), {"document_id": document_id})
        logger.info("Indexed document %s with %d chunks", document_id, result.ingestion.chunk_count)
        return result

    @staticmethod
    def _start(status: DocumentIngestion, state: IngestionState) -> str:
        status.operation_id = str(uuid4())
        status.state = state
        status.started_at = utcnow()
        status.finished_at = None
        status.chunk_count = 0
        status.error_code = None
        status.error_message = None
        return status.operation_id

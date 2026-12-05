import unicodedata
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db import utcnow
from app.errors import AppError
from app.models import Document, DocumentIngestion, IngestionState, Project
from app.schemas import DocumentOut, DocumentPage
from app.services.parsing import SUPPORTED_TYPES


class DocumentService:
    def __init__(self, sessions: sessionmaker, max_upload_bytes: int):
        self.sessions = sessions
        self.max_upload_bytes = max_upload_bytes

    def validate_name(self, filename: str) -> tuple[str, str]:
        name = unicodedata.normalize("NFC", filename.replace("\\", "/").rsplit("/", 1)[-1]).strip()
        if not name or len(name) > 255 or any(unicodedata.category(char) == "Cc" for char in name):
            raise AppError(422, "invalid_filename", "A filename of 1 to 255 characters is required.")
        file_type = PurePosixPath(name).suffix.lower().lstrip(".")
        if file_type not in SUPPORTED_TYPES:
            raise AppError(415, "unsupported_document", "Supported files are PDF, DOCX and PPTX.")
        return name, file_type

    def register_upload(self, organization_id: str, project_id: str, filename: str,
                        knowledge_type: str, source: bytes) -> tuple[DocumentOut, str | None]:
        name, file_type = self.validate_name(filename)
        if not source:
            raise AppError(422, "empty_document", "The document is empty.")
        if len(source) > self.max_upload_bytes:
            raise AppError(413, "upload_too_large", "The document exceeds the upload size limit.")

        source_key = sha256(unicodedata.normalize("NFC", name.casefold()).encode()).hexdigest()
        checksum = sha256(source).hexdigest()
        with self.sessions.begin() as session:
            project = session.get(Project, (organization_id, project_id), with_for_update=True)
            if project is None:
                raise AppError(404, "project_not_found", "Project not found in this organization.")
            versions = self._scope(organization_id, project_id).where(Document.source_key == source_key)
            duplicate = session.scalar(versions.join(Document.ingestion).where(
                Document.content_sha256 == checksum, DocumentIngestion.state != IngestionState.DELETED,
            ).order_by(Document.version.desc()).limit(1))
            if duplicate is not None:
                if duplicate.ingestion.state == IngestionState.DELETING:
                    raise AppError(409, "document_deleting", "Deletion is in progress for this document.")
                if duplicate.knowledge_type != knowledge_type:
                    raise AppError(409, "duplicate_metadata_mismatch", "This upload already has a different knowledge type.")
                return DocumentOut.model_validate(duplicate), None

            previous = session.scalar(versions.order_by(Document.version.desc()).limit(1))
            document = Document(
                id=str(uuid4()), organization_id=organization_id, project_id=project_id,
                source_name=name, source_key=source_key, file_type=file_type, size_bytes=len(source),
                source_bytes=source, content_sha256=checksum, knowledge_type=knowledge_type,
                version=previous.version + 1 if previous else 1,
                prior_version_id=previous.id if previous else None,
                ingestion=DocumentIngestion(state=IngestionState.PROCESSING, operation_id=str(uuid4()), started_at=utcnow()),
            )
            session.add(document)
            session.flush()
            return DocumentOut.model_validate(document), document.ingestion.operation_id

    def get(self, organization_id: str, project_id: str, document_id: str) -> DocumentOut:
        with self.sessions() as session:
            return DocumentOut.model_validate(self.require(session, organization_id, project_id, document_id))

    def list(self, organization_id: str, project_id: str, limit: int, offset: int) -> DocumentPage:
        with self.sessions() as session:
            if session.get(Project, (organization_id, project_id)) is None:
                raise AppError(404, "project_not_found", "Project not found in this organization.")
            query = self._scope(organization_id, project_id).join(Document.ingestion).where(
                DocumentIngestion.state != IngestionState.DELETED,
            ).order_by(Document.created_at.desc(), Document.id.desc()).limit(limit).offset(offset)
            items = [DocumentOut.model_validate(document) for document in session.scalars(query)]
            return DocumentPage(items=items, limit=limit, offset=offset)

    def require(self, session: Session, organization_id: str, project_id: str, document_id: str,
                *, lock: bool = False, include_deleted: bool = False) -> Document:
        query = self._scope(organization_id, project_id).where(Document.id == document_id)
        document = session.scalar(query.with_for_update() if lock else query)
        if document is None or (not include_deleted and document.ingestion.state == IngestionState.DELETED):
            raise AppError(404, "document_not_found", "Document not found in this project.")
        return document

    @staticmethod
    def _scope(organization_id: str, project_id: str):
        return select(Document).where(Document.organization_id == organization_id, Document.project_id == project_id)

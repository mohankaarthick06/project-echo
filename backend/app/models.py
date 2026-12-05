from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    DateTime, Enum, Float, ForeignKey, ForeignKeyConstraint, Index, LargeBinary, String,
    Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow


class IngestionState(StrEnum):
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    DELETING = "deleting"
    DELETED = "deleted"


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))


class Project(Base):
    __tablename__ = "projects"

    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "project_id"], ["projects.organization_id", "projects.id"]),
        UniqueConstraint("organization_id", "project_id", "source_key", "version"),
        Index("ix_documents_scope_created", "organization_id", "project_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(64))
    project_id: Mapped[str] = mapped_column(String(64))
    source_name: Mapped[str] = mapped_column(String(255))
    source_key: Mapped[str] = mapped_column(String(64))
    file_type: Mapped[str] = mapped_column(String(16))
    size_bytes: Mapped[int]
    content_sha256: Mapped[str] = mapped_column(String(64))
    knowledge_type: Mapped[str] = mapped_column(String(100))
    version: Mapped[int]
    prior_version_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"))
    source_bytes: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ingestion: Mapped["DocumentIngestion"] = relationship(lazy="selectin")
    meta: Mapped["DocumentMetadata | None"] = relationship(lazy="selectin", back_populates="document")


class DocumentIngestion(Base):
    __tablename__ = "document_ingestions"

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    state: Mapped[IngestionState] = mapped_column(
        Enum(IngestionState, values_callable=lambda states: [state.value for state in states],
             native_enum=False, create_constraint=True, name="ingestion_state")
    )
    operation_id: Mapped[str] = mapped_column(String(36))
    chunk_count: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(255))


class DocumentMetadata(Base):
    __tablename__ = "document_metadata"
    __table_args__ = (
        Index("ix_docmeta_external_id", "external_doc_id"),
        Index("ix_docmeta_source_type", "source_type"),
    )

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    external_doc_id: Mapped[str | None] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(64), default="upload")
    title: Mapped[str] = mapped_column(String(512), default="")
    author: Mapped[str | None] = mapped_column(String(255))
    channel_or_thread: Mapped[str | None] = mapped_column(String(255))
    timestamp: Mapped[str | None] = mapped_column(String(64))
    references_json: Mapped[str] = mapped_column(Text, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    document: Mapped["Document"] = relationship(back_populates="meta")


class MeetingRecord(Base):
    __tablename__ = "meeting_records"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "project_id"], ["projects.organization_id", "projects.id"]),
        Index("ix_meetings_scope_created", "organization_id", "project_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(64))
    project_id: Mapped[str] = mapped_column(String(64))
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"))
    external_meeting_id: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(512))
    source_type: Mapped[str] = mapped_column(String(64), default="transcript")
    audio_filename: Mapped[str | None] = mapped_column(String(255))
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    transcript_json: Mapped[str] = mapped_column(Text, default="[]")
    summary: Mapped[str] = mapped_column(Text, default="")
    topics_json: Mapped[str] = mapped_column(Text, default="[]")
    action_items_json: Mapped[str] = mapped_column(Text, default="[]")
    decisions_json: Mapped[str] = mapped_column(Text, default="[]")
    open_questions_json: Mapped[str] = mapped_column(Text, default="[]")
    speakers_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

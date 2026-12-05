"""Shared pytest fixtures for Member 1 (ingestion/enterprise/meetings) and Member 2 (RAG/retrieval)."""

from io import BytesIO
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.util import Inches
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Organization, Project
from app.retrieval.interfaces import InMemoryChunkRepository, RetrievedChunk
from app.services.documents import DocumentService
from app.services.ingestion import IngestionService
from app.services.parsing import DocumentParser
from app.services.text import TextChunker, TextCleaner


class FakeEmbeddings:
    batch_size = 2

    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


class FakeVectors:
    def __init__(self):
        self.staged = {}
        self.published = {}
        self.fail_stage = False
        self.fail_delete = False
        self.fail_ping = False
        self.fail_collection_check = False

    def ensure_collection(self):
        if self.fail_collection_check:
            raise ValueError("Collection dimension mismatch")

    def stage_chunks(self, chunks, vectors):
        assert len(chunks) == len(vectors)
        for chunk in chunks:
            self.staged[chunk.chunk_id] = chunk
        if self.fail_stage:
            raise RuntimeError("Qdrant failed after writing")

    def publish_document(self, organization_id, project_id, document_id):
        self.published.update(self.staged)
        self.staged.clear()

    def delete_document(self, organization_id, project_id, document_id):
        if self.fail_delete:
            raise RuntimeError("Qdrant unavailable")
        for points in (self.staged, self.published):
            for key, chunk in list(points.items()):
                if (chunk.organization_id, chunk.project_id, chunk.document_id) == (
                    organization_id,
                    project_id,
                    document_id,
                ):
                    del points[key]

    def ping(self):
        if self.fail_ping:
            raise RuntimeError("Qdrant unavailable")

    def list_chunks(
        self,
        organization_id,
        project_id,
        *,
        document_id=None,
        knowledge_types=None,
        limit=100,
        offset=None,
    ):
        items = [
            chunk
            for chunk in self.published.values()
            if chunk.organization_id == organization_id
            and chunk.project_id == project_id
            and (document_id is None or chunk.document_id == document_id)
            and (not knowledge_types or chunk.knowledge_type in knowledge_types)
        ]
        return items[:limit], None

    def search(
        self,
        organization_id,
        project_id,
        vector,
        *,
        document_id=None,
        knowledge_types=None,
        limit=10,
    ):
        from app.schemas import ChunkMatch

        items, _ = self.list_chunks(
            organization_id,
            project_id,
            document_id=document_id,
            knowledge_types=knowledge_types,
            limit=limit,
        )
        return [ChunkMatch(chunk=c, score=0.2) for c in items]


@pytest.fixture
def make_pptx():
    def create(*slides):
        presentation = Presentation()
        for text in slides:
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            textbox = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
            textbox.text = text
        stream = BytesIO()
        presentation.save(stream)
        return stream.getvalue()

    return create


@pytest.fixture
def sessions():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as session:
        session.add_all(
            [Organization(id="org_a", name="A"), Organization(id="org_b", name="B")]
        )
        session.flush()
        session.add_all(
            [
                Project(organization_id=org, id="proj", name="Project")
                for org in ("org_a", "org_b")
            ]
        )
    yield factory
    engine.dispose()


@pytest.fixture
def service(sessions):
    return IngestionService(
        DocumentService(sessions, 65536),
        DocumentParser(1_000_000),
        TextChunker(40, 8, TextCleaner()),
        FakeEmbeddings(),
        FakeVectors(),
    )


@pytest.fixture
def client(service):
    with TestClient(create_app(Settings(_env_file=None), ingestion=service)) as test_client:
        yield test_client


@pytest.fixture
def sample_chunks() -> list[RetrievedChunk]:
    """Sample multi-tenant chunks across organizations and projects."""
    return [
        RetrievedChunk(
            chunk_id="chunk_001",
            document_id="doc_001",
            organization_id="org_alpha",
            project_id="proj_1",
            content=(
                "During Q1, the team resolved the PostgreSQL connection pool exhaustion "
                "by introducing PgBouncer in transaction pooling mode and capping SQLAlchemy "
                "max_overflow to 10. Latency dropped by 42% after rollout."
            ),
            filename="postmortem_db_2025.pdf",
            page_number=5,
            source_location="Section 3.2",
            knowledge_type="postmortem",
            metadata={"indexed": True},
        ),
        RetrievedChunk(
            chunk_id="chunk_002",
            document_id="doc_002",
            organization_id="org_alpha",
            project_id="proj_1",
            content=(
                "The database migration checklist requires taking a logical snapshot, "
                "running Alembic upgrades in a staging replica, and verifying index build times."
            ),
            filename="migration_runbook.docx",
            page_number=2,
            source_location="Checklist",
            knowledge_type="runbook",
            metadata={"indexed": True},
        ),
        RetrievedChunk(
            chunk_id="chunk_003",
            document_id="doc_003",
            organization_id="org_alpha",
            project_id="proj_1",
            content=(
                "During Q1, the team resolved the PostgreSQL connection pool exhaustion "
                "by introducing PgBouncer in transaction pooling mode and capping SQLAlchemy "
                "max_overflow to 10."
            ),
            filename="weekly_sync_notes.pptx",
            page_number=9,
            source_location="Slide 9",
            knowledge_type="meeting_notes",
            metadata={"indexed": True},
        ),
        RetrievedChunk(
            chunk_id="chunk_004",
            document_id="doc_004",
            organization_id="org_alpha",
            project_id="proj_1",
            content=(
                "Qdrant vector indexing uses 384-dimensional cosine similarity vectors "
                "generated with sentence-transformers/all-MiniLM-L6-v2."
            ),
            filename="architecture_overview.pdf",
            page_number=11,
            source_location="Section 5",
            knowledge_type="architecture",
            metadata={"indexed": True},
        ),
        RetrievedChunk(
            chunk_id="chunk_other_proj",
            document_id="doc_901",
            organization_id="org_alpha",
            project_id="proj_secret",
            content="Secret Project X uses a confidential PgBouncer override key and custom shard.",
            filename="secret_proj_x.pdf",
            page_number=1,
            knowledge_type="architecture",
            metadata={"indexed": True},
        ),
        RetrievedChunk(
            chunk_id="chunk_other_org",
            document_id="doc_902",
            organization_id="org_beta",
            project_id="proj_1",
            content="Beta Corp resolved PostgreSQL pool exhaustion by switching to Citus.",
            filename="beta_notes.pdf",
            page_number=4,
            knowledge_type="postmortem",
            metadata={"indexed": True},
        ),
    ]


@pytest.fixture
def chunk_repo(sample_chunks: list[RetrievedChunk]) -> InMemoryChunkRepository:
    """In-memory repository preloaded with multi-tenant sample chunks."""
    return InMemoryChunkRepository(sample_chunks)

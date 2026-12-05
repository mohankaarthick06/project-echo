from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.util import Inches
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Organization, Project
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
                if (chunk.organization_id, chunk.project_id, chunk.document_id) == (organization_id, project_id, document_id):
                    del points[key]

    def ping(self):
        if self.fail_ping:
            raise RuntimeError("Qdrant unavailable")

    def list_chunks(self, organization_id, project_id, *, document_id=None, knowledge_types=None, limit=100, offset=None):
        items = [
            chunk for chunk in self.published.values()
            if chunk.organization_id == organization_id
            and chunk.project_id == project_id
            and (document_id is None or chunk.document_id == document_id)
            and (not knowledge_types or chunk.knowledge_type in knowledge_types)
        ]
        return items[:limit], None

    def search(self, organization_id, project_id, vector, *, document_id=None, knowledge_types=None, limit=10):
        from app.schemas import ChunkMatch

        items, _ = self.list_chunks(
            organization_id, project_id, document_id=document_id, knowledge_types=knowledge_types, limit=limit,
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
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as session:
        session.add_all([Organization(id="org_a", name="A"), Organization(id="org_b", name="B")])
        session.flush()
        session.add_all([Project(organization_id=org, id="proj", name="Project") for org in ("org_a", "org_b")])
    yield factory
    engine.dispose()


@pytest.fixture
def service(sessions):
    return IngestionService(
        DocumentService(sessions, 65536), DocumentParser(1_000_000),
        TextChunker(40, 8, TextCleaner()), FakeEmbeddings(), FakeVectors(),
    )


@pytest.fixture
def client(service):
    with TestClient(create_app(Settings(_env_file=None), ingestion=service)) as client:
        yield client

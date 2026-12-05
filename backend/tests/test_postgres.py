import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db import Base
from app.config import Settings
from app.main import create_app
from app.models import Document, Organization, Project
from app.services.documents import DocumentService
from app.services.embedding import EmbeddingService
from app.services.ingestion import IngestionService
from app.services.parsing import DocumentParser
from app.services.text import TextChunker, TextCleaner
from app.services.vectors import QdrantService


@pytest.fixture
def postgres_sessions():
    url = os.environ.get("ECHO_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set ECHO_TEST_DATABASE_URL to run PostgreSQL integration tests")
    engine = create_engine(url)
    if engine.dialect.name != "postgresql":
        pytest.fail("ECHO_TEST_DATABASE_URL must point to PostgreSQL")
    schema = f"echo_test_{uuid4().hex}"
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        scoped = engine.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(scoped)
        sessions = sessionmaker(scoped)
        with sessions.begin() as session:
            session.add_all([Organization(id="a", name="A"), Organization(id="b", name="B")])
            session.flush()
            session.add(Project(id="project", organization_id="a", name="Project"))
        yield sessions
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def test_postgres_bytes_status_and_tenant_constraint(postgres_sessions):
    source = b"document\x00binary"
    service = DocumentService(postgres_sessions, 100)
    result, operation = service.register_upload("a", "project", "report.pdf", "general", source)
    assert operation and result.ingestion.state == "processing"
    with postgres_sessions() as session:
        document = session.get(Document, result.id)
        assert document.source_bytes == source
        assert document.ingestion.started_at == result.ingestion.started_at
        assert document.ingestion.finished_at is None
        document.organization_id = "b"
        with pytest.raises(IntegrityError):
            session.flush()


def test_postgres_concurrent_duplicate_uploads(postgres_sessions):
    service = DocumentService(postgres_sessions, 100)
    barrier = Barrier(2, timeout=10)

    def upload():
        barrier.wait()
        return service.register_upload("a", "project", "test.pdf", "general", b"same file")

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: upload(), range(2)))
    assert len({document.id for document, _ in results}) == 1
    assert sum(operation is not None for _, operation in results) == 1
    with postgres_sessions() as session:
        assert len(session.scalars(select(Document)).all()) == 1


def test_upload_lifecycle_with_postgres_and_qdrant(postgres_sessions, make_pptx):
    qdrant = pytest.importorskip("qdrant_client")
    qdrant_client = qdrant.QdrantClient(":memory:")
    vectors = QdrantService(qdrant_client, "ingestion_test", 32)
    service = IngestionService(
        DocumentService(postgres_sessions, 65536), DocumentParser(1_000_000),
        TextChunker(40, 8, TextCleaner()), EmbeddingService("hash", 32, 2, backend="hash"), vectors,
    )
    scope = {"organization_id": "a", "project_id": "project"}
    source = make_pptx("Commissioning results", "Calibration records")
    try:
        with TestClient(create_app(Settings(_env_file=None), ingestion=service)) as client:
            response = client.post("/api/v1/documents/upload", data=scope, files={"file": ("report.pptx", source)})
            assert response.status_code == 201, response.text
            document = response.json()["data"]
            assert document["ingestion"]["state"] == "indexed"
            with postgres_sessions() as session:
                assert session.get(Document, document["id"]).source_bytes == source

            chunks, _ = vectors.list_chunks("a", "project", document_id=document["id"])
            assert {(chunk.page_number, chunk.content) for chunk in chunks} == {
                (1, "Commissioning results"), (2, "Calibration records"),
            }
            assert vectors.list_chunks("b", "project") == ([], None)

            url = f"/api/v1/documents/{document['id']}"
            assert client.post(f"{url}/reindex", params=scope).status_code == 200
            assert vectors.list_chunks("a", "project", document_id=document["id"])[0] == chunks
            assert client.delete(url, params=scope).status_code == 204
            assert vectors.list_chunks("a", "project") == ([], None)
            with postgres_sessions() as session:
                deleted = session.get(Document, document["id"])
                assert deleted.source_bytes is None
                assert deleted.ingestion.state == "deleted"
    finally:
        qdrant_client.close()

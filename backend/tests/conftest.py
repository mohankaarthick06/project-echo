"""Pytest path setup and shared sample organizational chunks."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.retrieval.interfaces import InMemoryChunkRepository, RetrievedChunk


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
        ),
        # Different project in same org (must stay isolated)
        RetrievedChunk(
            chunk_id="chunk_other_proj",
            document_id="doc_901",
            organization_id="org_alpha",
            project_id="proj_secret",
            content=(
                "Secret Project X uses a confidential PgBouncer override key and custom shard."
            ),
            filename="secret_proj_x.pdf",
            page_number=1,
            knowledge_type="architecture",
        ),
        # Different org (must stay isolated)
        RetrievedChunk(
            chunk_id="chunk_other_org",
            document_id="doc_902",
            organization_id="org_beta",
            project_id="proj_1",
            content=(
                "Beta Corp resolved PostgreSQL pool exhaustion by switching to Citus."
            ),
            filename="beta_notes.pdf",
            page_number=4,
            knowledge_type="postmortem",
        ),
    ]


@pytest.fixture
def chunk_repo(sample_chunks: list[RetrievedChunk]) -> InMemoryChunkRepository:
    """In-memory repository preloaded with multi-tenant sample chunks."""
    return InMemoryChunkRepository(sample_chunks)

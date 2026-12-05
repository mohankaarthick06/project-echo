from app.schemas.memory import ChunkInput
from app.services.entity_resolution import EntityResolutionService
from app.services.memory_extraction import MemoryExtractionService


def test_structured_extraction_preserves_provenance():
    chunk = ChunkInput(
        chunk_id="chunk_002",
        document_id="doc_002",
        organization_id="org_001",
        project_id="project_002",
        content="The team resolved the database migration issue with PostgreSQL.",
        page_number=3,
        source_name="review.docx",
    )
    memories = MemoryExtractionService().extract_chunk(chunk)
    assert memories
    assert all(memory.source_document_id == "doc_002" for memory in memories)
    assert all(memory.source_chunk_id == "chunk_002" for memory in memories)


def test_entity_resolution_normalizes_names():
    service = EntityResolutionService()
    assert service.normalize("  Project Echo  ") == "project_echo"
    assert service.resolve("Project Echo", "project") == "entity_project_project_echo"

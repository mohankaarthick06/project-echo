# Project Echo ingestion handoff

The document routes, response conventions, and chunk schema are recorded in [PROJECT_CONTRACTS.md](../PROJECT_CONTRACTS.md).

## States and versioning

`processing` marks a persisted attempt. `indexed` confirms indexing completed. `failed` includes the indexing error. `deleting` can be retried with `DELETE`. `deleted` is an internal tombstone excluded from document reads. Status timestamps are ISO 8601. A duplicate upload returns the retained document even if indexing is still `processing` or has `failed`. Use the status endpoint and `POST /reindex` to retry a failed or interrupted attempt.

Filename matching is Unicode-normalized and case-insensitive within each organization and project. The same filename and SHA-256 digest return the existing version. Changes to file bytes create a new version with a new document ID and `prior_version_id` pointing to the previous version. The API returns `409` if the same filename and bytes are submitted with a different `knowledge_type`. Versions remain individually available and searchable until deleted. A consumer that wants the newest version must select it before filtering by `document_id`.

Reindexing replaces a version’s existing chunks. If parsing, the first embedding batch, or the collection check fails before replacement starts, an already indexed version keeps its published chunks and records the latest error. Requests to reindex artifacts managed by another ingestion pipeline return `409 reindex_unsupported`. Chunk IDs are deterministic for a document UUID, extraction section, and character offset. Clear downstream caches on reindex because processing settings can change chunk content and boundaries. Clients may see a temporary gap after replacement starts. PostgreSQL and Qdrant commit separately. An interruption near publishing can leave vectors visible while SQL still reports `processing`. Repeat reindex or delete to reconcile the two stores, and consult the status endpoint when confirmed indexing completion matters.

## Python retrieval contract

Member 2 can instantiate `QdrantService` with the same settings as the API. Use `list_chunks` for metadata export or `search` for cosine similarity. Both methods require an organization ID and project ID and accept an optional document ID.

```python
from app.config import Settings
from app.services.embedding import EmbeddingService
from app.services.vectors import QdrantService

settings = Settings()
store = QdrantService.from_settings(settings)
embedder = EmbeddingService(
    settings.embedding_model, settings.embedding_dimension, settings.embedding_batch_size,
    backend=settings.embedding_backend,
)

try:
    chunks, next_offset = store.list_chunks("org_demo", "project_echo", limit=100)
    while next_offset is not None:
        more, next_offset = store.list_chunks("org_demo", "project_echo", offset=next_offset)
        chunks.extend(more)

    vector = embedder.embed(["What did the commissioning test measure?"])[0]
    matches = store.search("org_demo", "project_echo", vector, limit=5)
finally:
    store.client.close()
```

`list_chunks` returns `list[Chunk]` and an opaque pagination offset. `search` returns `list[ChunkMatch]` with `chunk` and `score`. Use `Chunk.model_dump()` to serialize the seven shared fields. For direct Qdrant access, filter on both `organization_id` and `project_id` plus `indexed=true`. `indexed` is the internal publication flag and the only field beyond the shared payload. The Qdrant point ID equals `chunk_id`.

## Sample chunks for Members 2, 3, and 4

The JSON fixture contains excerpts from PDF, DOCX, and PPTX sources. Member 2 can use it to exercise retrieval and citations. Members 3 and 4 can use the same payloads to test downstream consumption. Chunk windows stay within each known page or slide. [Sample chunks](../samples/chunks.json)

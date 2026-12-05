# Project Echo shared contracts

This document records the implemented Phase 1 and 2 interfaces. The [implementation plan](implementation_plan.md) contains draft contracts for later phases. FastAPI publishes the current request and response schemas at `/openapi.json` and interactive documentation at `/docs`.

## Document API

The base path is `/api/v1/documents`. Supply `organization_id` and `project_id` as multipart fields for upload and as query parameters for the other document routes. These IDs accept 1 to 64 ASCII letters, digits, underscores, or hyphens. The `id` in a document response is the UUID used as `document_id` in URLs and chunks.

| Method and path | Request and result |
| --- | --- |
| `POST /api/v1/documents/upload` | Multipart `file`, scope fields, and optional `knowledge_type`. The default is `general`. The result is a `DocumentOut` with status `201` for a newly indexed version or `200` for an existing upload. |
| `GET /api/v1/documents` | Lists documents as `items`, `limit`, and `offset`. `limit` defaults to 50 and accepts 1 to 200. `offset` defaults to 0. |
| `GET /api/v1/documents/{document_id}` | Returns `DocumentOut`, including `ingestion`. |
| `GET /api/v1/documents/{document_id}/status` | Returns `IngestionStatus` with the state, chunk count, timestamps, and any processing error. |
| `POST /api/v1/documents/{document_id}/reindex` | Rebuilds an uploaded PDF, DOCX, or PPTX version from its original bytes and returns `DocumentOut`. |
| `DELETE /api/v1/documents/{document_id}` | Removes the vectors and source bytes and keeps a version tombstone. Successful deletion and deletion retries return `204` with an empty body. |

Successful responses with bodies use `{"data": ...}`. Errors use `{"error": {"code": "...", "message": "..."}}` with optional `details`. A persisted parsing or indexing error includes `error.details.document_id`. Request validation errors return field locations in `details`. Common status codes are `404` for a missing project or a document outside the requested scope, `409` for conflicts, `413` for size violations, `415` for unsupported extensions, `422` for malformed or empty uploads, and `503` for dependency failures.

`GET /health` checks API liveness. `GET /health/ready` checks the database schema and vector store. Scope parameters select records. Deployments serving untrusted clients need an access layer that authenticates callers and authorizes both scope IDs before forwarding API or retrieval requests.

## Shared chunk format

```json
{
  "chunk_id": "d962520d-674a-589f-b068-b7ada7194ff3",
  "document_id": "285829fe-d159-44d1-b519-bbbc642b5dc0",
  "organization_id": "org_demo",
  "project_id": "project_echo",
  "content": "The commissioning test recorded outlet pressure and flow rate at three valve settings.",
  "page_number": 5,
  "source_name": "commissioning-report.pdf",
  "knowledge_type": "technical_report"
}
```

Document and chunk IDs are opaque strings to consumers. Ingestion generates UUIDs and uses the chunk ID as the Qdrant point ID. `page_number` is one-based for PDF pages, PPTX slides and saved DOCX rendered page breaks. It is `null` when DOCX pagination is unavailable. `source_name` retains the file extension. `knowledge_type` accepts 1 to 100 ASCII letters, digits, underscores, or hyphens.

`app.schemas.Chunk` is the shared Pydantic model. Qdrant stores the seven fields plus the internal `indexed` publication flag. Direct Qdrant reads must filter by `organization_id`, `project_id`, and `indexed=true`. Pass the organization and project to both Python retrieval methods. See the [member handoff](docs/HANDOFF.md) for a usage example and [sample chunks](samples/chunks.json) for fixtures.

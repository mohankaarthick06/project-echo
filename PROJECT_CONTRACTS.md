# Project Echo --- Canonical Shared Contracts

This document reconciles and defines the canonical integrated contracts across all four Project Echo modules under `backend/app/`. FastAPI publishes live OpenAPI schemas at `/openapi.json` and Swagger UI at `/docs`.

---

## 1. Organization & Project Scope Context

- `organization_id` and `project_id` (`ScopeId`: 1--64 ASCII letters, digits, `_`, `-`) are mandatory across ingestion, retrieval, RAG, memory, graph, and discovery APIs.
- All database, vector, graph, conversation, and notification queries must enforce organization and project isolation before returning records or passing content to Adaption.
- **Memory & Graph APIs** require the `X-Organization-ID` header matching the payload `organization_id`.
- **Discovery APIs** use `AccessContext` resolved via `dev_authenticate` (`X-Principal-ID`, development-only placeholder until OIDC/JWT authentication is added; never bypasses scope authorization in production).

---

## 2. Document Metadata & Ingestion API (Member 1)

Canonical SQLAlchemy `Base` and session factory live in `backend/app/db.py` and `backend/app/models.py` (PostgreSQL primary; `LOCAL_MODE=true` enables SQLite fallback).

| Method & Path | Purpose |
| --- | --- |
| `POST /api/v1/documents/upload` | Multipart `file` (PDF/DOCX/PPTX), `organization_id`, `project_id`, `knowledge_type` -> `DocumentOut` |
| `GET /api/v1/documents` | Paginated `DocumentPage` (`limit` 1--200, `offset`) |
| `GET /api/v1/documents/{document_id}` | `DocumentOut` with `IngestionStatus` |
| `GET /api/v1/documents/{document_id}/status` | `IngestionStatus` (`processing`, `indexed`, `failed`, `deleting`, `deleted`) |
| `POST /api/v1/documents/{document_id}/reindex` | Rebuilds chunks/vectors from stored `source_bytes` |
| `DELETE /api/v1/documents/{document_id}` | Removes Qdrant vectors & source bytes (`204`) |
| `POST /api/v1/enterprise/ingest`, `POST /api/v1/enterprise/load-demo`, `GET /api/v1/enterprise/stats` | Multi-source enterprise batch ingestion & corpus stats |
| `POST /api/v1/meetings/analyze`, `POST /api/v1/meetings/transcribe-audio`, `GET /api/v1/meetings` | Meeting & audio intelligence |
| `GET /health`, `GET /health/ready` | Liveness and PostgreSQL + Qdrant readiness checks |

---

## 3. Canonical Chunk, Embedding & Qdrant Conventions (Members 1 & 2)

- **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, L2-normalized, Cosine similarity).
- **Reranker Model:** `BAAI/bge-reranker-v2-m3`.
- **Qdrant Collection:** `echo_chunks`
- **Qdrant Payload Fields:**
  - `chunk_id` (string UUID, also Qdrant point ID)
  - `document_id` (string UUID)
  - `organization_id` (string)
  - `project_id` (string)
  - `content` (string)
  - `page_number` (`int | null`, 1-based for PDF/PPTX/rendered DOCX breaks)
  - `source_name` (string filename with extension; mapped to `filename` in `RetrievedChunk`)
  - `knowledge_type` (string)
  - `indexed` (boolean; **`true` only after publication** — all Qdrant reads/scrolls MUST filter `organization_id`, `project_id`, and `indexed=true`)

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

---

## 4. Centralized Adaption LLM & RAG Contracts (Member 2)

- **Mandatory LLM Provider:** `adaption` SDK via `backend/app/llm/` (`ADAPTION_API_KEY`, `ADAPTION_MODEL`). Missing credentials return HTTP `503` (`llm_not_configured`) with no silent fallback.
- **RAG Endpoints:**
  - `POST /api/v1/rag/query` (`RAGQueryRequest` -> `RAGQueryResponse`)
  - `POST /api/v1/rag/conversations` (`ConversationCreateRequest` -> `ConversationResponse`)
  - `GET /api/v1/rag/conversations/{conversation_id}` (scoped by `organization_id` & `project_id`)
  - `GET /api/v1/rag/health` (`RAGHealthResponse`)
  - Legacy/Enterprise aliases: `POST /api/v1/retrieval/search`, `POST /api/v1/qa/ask`, `POST /api/v1/eval/run`, `GET /api/v1/eval/latest`

**Canonical `Citation` Schema:**

```json
{
  "document_id": "285829fe-d159-44d1-b519-bbbc642b5dc0",
  "chunk_id": "d962520d-674a-589f-b068-b7ada7194ff3",
  "filename": "commissioning-report.pdf",
  "page_number": 5,
  "source_location": "Section 3.2",
  "excerpt": "The commissioning test recorded outlet pressure...",
  "score": 0.91
}
```

---

## 5. Organizational Memory & Knowledge Graph Contracts (Member 3)

- **Memory Types:** `decision`, `discussion`, `event`, `project_update`, `problem`, `solution`, `action_item`, `lesson_learned`.
- **SQLAlchemy Models (`backend/app/models.py` on shared `app.db.Base`):** `MemoryRecord`, `MemoryEntity`, `ExtractionJob`.
- **Provenance:** Every memory record and Neo4j relationship preserves `organization_id`, `project_id`, `source_document_id`, and `source_chunk_id`.
- **Endpoints:**
  - `POST /api/v1/memory/extract`, `GET /api/v1/memory`, `GET /api/v1/memory/project/{project_id}`, `GET /api/v1/memory/history/{memory_id}`, `GET /api/v1/memory/{memory_id}`
  - `POST /api/v1/relationships/extract`, `GET /api/v1/graph/relationships`, `GET /api/v1/conflicts`, `GET /api/v1/decisions/{memory_id}`

---

## 6. Forgotten Knowledge Discovery Contracts (Member 4)

- **Integration Adapters (`backend/app/discovery/integration.py`):**
  - `UploadedDocumentSources`: re-validates persisted bytes/hashes against Member 1's `Document` & `DocumentIngestion` (`state == "indexed"`).
  - `Member2Retrieval`: invokes Member 2's `HybridRetriever` and `BGECrossEncoderReranker` enforcing `echo_chunks` and `indexed=true`.
  - `Member3Memory`: attaches non-superseded `solution` / `decision` / `lesson_learned` records from Member 3.
  - `AdaptionExplanation`: generates relevance explanations via centralized Adaption `LLMService`.
- **Endpoints (`Envelope[T]` responses):**
  - `POST /api/v1/discovery/search`
  - `GET /api/v1/discovery/notifications`
  - `GET /api/v1/discovery/notifications/{notification_id}`
  - `PATCH /api/v1/discovery/notifications/{notification_id}/read`

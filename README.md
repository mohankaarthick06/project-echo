# Project Echo - Member 3 Memory and Graph Service

This repository contains the Member 3 implementation for Phase 5 and Phase 6:
organizational memory extraction/persistence and Neo4j knowledge graph
intelligence.

## Setup

```powershell
cd backend
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Open the Swagger documentation at `http://127.0.0.1:8000/docs`.

The default database is SQLite. Set `DATABASE_URL` to a PostgreSQL URL for
shared or deployed environments. Set `MOCK_EXTRACTION=false` and
`GROQ_API_KEY` to enable Groq/LangChain extraction.

Neo4j is optional. When `NEO4J_PASSWORD` is empty, graph relationships are
stored in a process-local fallback for development and tests. Set Neo4j
configuration to persist relationships in Neo4j.

## APIs

All read/write memory and graph APIs require `X-Organization-ID`.

- `POST /api/v1/memory/extract`
- `GET /api/v1/memory`
- `GET /api/v1/memory/{memory_id}`
- `GET /api/v1/memory/project/{project_id}`
- `GET /api/v1/memory/history/{memory_id}`
- `POST /api/v1/relationships/extract`
- `GET /api/v1/graph/relationships`
- `GET /api/v1/conflicts`
- `GET /api/v1/decisions/{memory_id}`

## Tests

```powershell
cd backend
pytest -q
```

## Integration boundaries

- Source input follows `PROJECT_CONTRACTS.md`.
- PostgreSQL is the canonical memory store.
- Neo4j is a derived graph index.
- Member 4 should consume memory and graph APIs and must not perform extraction
  orchestration or maintain a duplicate retrieval engine.

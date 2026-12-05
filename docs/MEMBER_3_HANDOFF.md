# Member 3 Handoff

## Completed

- Structured memory extraction with Groq/LangChain support and a mock/heuristic
  fallback.
- SQLAlchemy PostgreSQL-compatible memory and extraction job schemas.
- Provenance-preserving memory APIs and historical memory versions.
- Entity extraction and normalized entity resolution identifiers.
- Neo4j graph service with constraints and relationship provenance.
- Relationship extraction, conflict review records, and decision lookup.
- Organization isolation in all implemented APIs.
- Sample data and focused unit/API tests.

## Environment variables

See `backend/.env.example`.

## Integration notes

Replace or configure `MOCK_EXTRACTION=true` for integration. The Groq provider
uses LangChain only when `GROQ_API_KEY` is present. Neo4j uses a process-local
fallback until `NEO4J_PASSWORD` is configured.

Conflict detection intentionally returns evidence for human review and does not
automatically mark or resolve differences.

## Known limitations

- The heuristic extractor creates memory candidates from source-language
  patterns and should be replaced or supplemented by validated model output in
  production.
- SQLite is used for local development; PostgreSQL is selected through
  `DATABASE_URL`.
- The graph fallback is not persistent or distributed.
- Historical versions are persisted as separate records. A dedicated
  supersede operation can be added once the shared contract settles.

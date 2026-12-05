# Project Echo - Member 3 Contracts

## Shared source chunk

```json
{
  "chunk_id": "chunk_001",
  "document_id": "doc_001",
  "organization_id": "org_001",
  "project_id": "project_001",
  "content": "The team selected PostgreSQL.",
  "page_number": 5,
  "source_name": "project_report.pdf",
  "knowledge_type": "technical_report"
}
```

All memory records and graph relationships must preserve `organization_id`,
`project_id`, `source_document_id`, and `source_chunk_id`.

## Memory types

`decision`, `discussion`, `event`, `project_update`, `problem`, `solution`,
`action_item`, `lesson_learned`.

## Organization isolation

Read and write memory APIs require `X-Organization-ID`. It must match
`organization_id` in the extraction request and in source chunks.


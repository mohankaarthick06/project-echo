# Project Echo --- Implementation Plan

**Event:** TRIVORA 2026\
**Project:** AI-Powered Organizational Memory System\
**Team:** 4 members\
**Development approach:** Parallel, contract-first, AI-assisted
development

## 1. Objective

Build a system that captures, organizes, retains, connects and retrieves
organizational knowledge from documents, reports, meeting transcripts
and text inputs. Users should be able to ask natural-language questions,
receive grounded answers with original-source references, understand
historical context and discover overlooked knowledge that may help
current work.

The key innovation is **Forgotten Knowledge Discovery**: finding
potentially useful historical knowledge related to a current issue,
explaining its relevance and citing the original source.

The project must also demonstrate evaluation of AI outputs, responsible
information handling, at least one cloud-deployed functional component,
architecture documentation and a reproducible demo.

## 2. Technology Stack

  Layer                 Technology
  --------------------- ------------------------------------
  Frontend              React, Tailwind CSS
  Backend               Python, FastAPI
  LLM                   Adaption API (via centralized LLM service)
  Orchestration         LangChain
  Embeddings            Hugging Face Sentence Transformers
  Vector database       Qdrant
  Relational database   PostgreSQL
  Knowledge graph       Neo4j
  Keyword retrieval     BM25
  Reranking             BGE cross-encoder reranker
  Document parsing      PyMuPDF, python-docx, python-pptx
  Background jobs       Celery + Redis, if required
  Deployment            Docker + selected cloud platform

### Architecture principles

1.  PostgreSQL is the canonical store for structured application records
    and document metadata.
2.  Qdrant stores vector representations and searchable chunk payloads.
3.  Neo4j stores relationships between entities, projects, decisions and
    events.
4.  Qdrant and Neo4j are derived indexes and should be rebuildable where
    practical.
5.  Preserve provenance from every answer, memory and discovery
    recommendation to its source document and chunk.
6.  Enforce organization/project permissions before retrieved content is
    sent to the LLM.
7.  Keep retrieval, database and LLM operations behind reusable service
    interfaces. Centralize all LLM access in a single shared LLM service
    configured with `ADAPTION_API_KEY` and `ADAPTION_MODEL` from
    environment variables (never hardcoded); individual modules must not
    introduce separate LLM providers or direct provider clients.
8.  Keep the Adaption provider implementation modular behind the
    centralized LLM service interface so it can be unit-tested and
    mocked independently of downstream modules.
9.  Start with modular services and LangChain; add LangGraph or
    multi-agent orchestration only if a demonstrated requirement
    justifies it.

## 3. Four-Member Phase Allocation

All four members can develop simultaneously after agreeing on shared
contracts, schemas and module boundaries.

### Member 1 --- Foundation + Knowledge Ingestion

**Phase 1: Project Foundation** - Establish the monorepo and backend
structure. - Configure FastAPI and Swagger/OpenAPI. - Configure
PostgreSQL and SQLAlchemy. - Define common models and schemas. - Set up
environment-variable handling (including `ADAPTION_API_KEY` and
`ADAPTION_MODEL`), logging and error handling. - Establish the
centralized, modular Adaption LLM service interface with LangChain
support (no hardcoded API keys). - Establish organization, project and
document metadata structures. - Document API conventions and integration
points.

**Phase 2: Knowledge Ingestion** - Implement PDF, DOCX and PPTX
upload. - Extract text while preserving page/source information. - Clean
and normalize extracted content. - Split content into configurable
chunks with overlap. - Generate embeddings using Sentence
Transformers. - Store vectors and chunk payloads in Qdrant. - Store
document metadata and ingestion status in PostgreSQL. - Implement
duplicate/version handling and failure states. - Provide sample chunks
and a stable interface for downstream modules.

**Deliverables:** Working ingestion APIs, PostgreSQL models/migrations,
Qdrant integration, parsing/chunking/embedding services, sample data,
tests, README and `.env.example`.

**Out of scope:** RAG answer generation, graph intelligence and
Forgotten Knowledge UI.

### Member 2 --- Basic RAG + Advanced Retrieval

**Phase 3: Basic RAG** - Integrate Adaption through LangChain using the
centralized LLM service (reading `ADAPTION_API_KEY` and `ADAPTION_MODEL`
from environment variables; do not introduce a separate LLM provider). - Create
reusable prompt templates. - Implement semantic retrieval through the
agreed retrieval interface. - Generate grounded answers from retrieved
chunks. - Return citations including document name, page and chunk
identifiers. - Support conversation IDs and contextual follow-ups. -
Handle insufficient evidence without fabricating answers.

**Phase 4: Advanced Retrieval** - Implement BM25 keyword retrieval. -
Implement dense vector + keyword hybrid retrieval. - Merge ranked
results using Reciprocal Rank Fusion (RRF). - Add BGE cross-encoder
reranking. - Add query rewriting/expansion where useful. - Add Maximal
Marginal Relevance (MMR). - Add deduplication and contextual
compression. - Make retrieval parameters configurable and measurable.

**Deliverables:** RAG/query APIs, reusable retrieval interface,
Adaption/LangChain integration via the centralized LLM service, hybrid
retrieval and reranking pipeline, prompt templates, citation formatter,
tests (including modular provider tests) and evaluation dataset.

**Out of scope:** Document ingestion, duplicate memory extraction and
frontend application.

### Member 3 --- Organizational Memory + Knowledge Graph

**Phase 5: Organizational Memory** - Extract decisions, discussions,
events, project updates, problems, solutions and action items. -
Identify entities such as people, teams and projects when present in
source content. - Convert extracted information into validated
structured memory records. - Store memory type, content, timestamp,
project, confidence and source references. - Preserve historical
versions rather than silently overwriting earlier knowledge. - Provide
APIs to query memories by project, type, entity and time. - Record
extraction status and errors.

**Phase 6: Knowledge Graph and Intelligence** - Configure Neo4j and
define graph conventions. - Model entities and relationships between
projects, people, decisions, events and issues. - Implement entity
resolution and deduplication. - Extract and persist relationships with
source provenance. - Connect related information across projects. -
Implement conflict detection for potentially contradictory or outdated
information. - Retrieve decision history and documented reasoning. -
Provide graph and intelligence APIs for other modules.

**Deliverables:** Memory extraction service, PostgreSQL memory schemas,
Neo4j integration, entity resolution, relationship extraction,
conflict/decision intelligence APIs, tests and setup documentation.

**Out of scope:** A separate RAG engine, frontend screens and Forgotten
Knowledge orchestration.

### Member 4 --- Forgotten Knowledge Discovery + Frontend

**Phase 7: Forgotten Knowledge Discovery** - Accept a current issue,
discussion or project update. - Identify key concepts, entities and
problem descriptions. - Retrieve similar historical knowledge through
Member 2's retrieval interface. - Use Member 3's memory and graph
interfaces to discover connected historical records. - Rank candidates
using semantic similarity, project relevance, recency and evidence
quality. - Identify potentially reusable solutions, decisions and
lessons. - Explain why each result may be relevant. - Include source
document, chunk and page references. - Distinguish possible similarity
from a confirmed solution. - Return a stable discovery response for the
frontend.

**Phase 8: Frontend** - Build a responsive React + Tailwind
application. - Create an organizational dashboard. - Create document
upload and management screens. - Create an AI Memory Chat interface. -
Create a Forgotten Knowledge Discovery interface. - Create a knowledge
graph visualization. - Create decision intelligence and conflict
views. - Display citations and source details. - Implement loading,
empty, error and success states. - Integrate with backend APIs using
agreed contracts.

**Deliverables:** Discovery service/API, React frontend, mock-data mode,
API integration, tests and setup documentation.

**Out of scope:** A new ingestion pipeline, duplicate RAG engine and
duplicate memory extraction service.

## 4. Parallel Development: Contract-First Approach

Do not make one member wait for another member's implementation. Agree
on shared schemas, API contracts, module boundaries and naming
conventions first.

Each member should: 1. Implement against the agreed contracts. 2. Use
realistic mock data when a dependency is not ready. 3. Write tests
against the agreed input/output contract. 4. Keep mock and real
implementations behind the same interface. 5. Replace mock providers
with real services during integration. 6. Propose shared-contract
changes for team review before changing them.

### Example chunk contract

``` json
{
  "chunk_id": "chunk_001",
  "document_id": "doc_001",
  "organization_id": "org_001",
  "project_id": "project_001",
  "content": "The project faced a database migration issue.",
  "page_number": 5,
  "source_name": "project_report.pdf",
  "knowledge_type": "technical_report"
}
```

Member 1 produces this representation. Member 2 consumes it for
retrieval. Member 3 consumes source chunks for memory extraction. Member
4 consumes standardized retrieval and memory results for discovery.

### Example RAG response contract

``` json
{
  "answer": "The migration issue was resolved by ...",
  "citations": [
    {
      "document_id": "doc_001",
      "chunk_id": "chunk_001",
      "filename": "project_report.pdf",
      "page_number": 5
    }
  ],
  "conversation_id": "conv_001"
}
```

These are starting examples. The team must finalize exact
request/response schemas, validation rules and error formats in
`PROJECT_CONTRACTS.md`.

## 5. Repository Structure

``` text
project-echo/
├── PROJECT_MASTER_PROMPT.md
├── PROJECT_CONTRACTS.md
├── SYSTEM_ARCHITECTURE.md
├── DEVELOPMENT_GUIDELINES.md
├── IMPLEMENTATION_PLAN.md
├── MEMBER_TASKS/
│   ├── MEMBER_1_PROMPT.md
│   ├── MEMBER_2_PROMPT.md
│   ├── MEMBER_3_PROMPT.md
│   └── MEMBER_4_PROMPT.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   ├── database/
│   │   ├── schemas/
│   │   ├── security/
│   │   ├── llm/             # Shared centralized Adaption LLM service
│   │   ├── ingestion/       # Member 1
│   │   ├── rag/             # Member 2
│   │   ├── retrieval/       # Member 2
│   │   ├── memory/          # Member 3
│   │   ├── graph/           # Member 3
│   │   ├── intelligence/    # Member 3
│   │   └── discovery/       # Member 4
│   ├── tests/
│   └── requirements.txt
├── frontend/                # Member 4
├── sample_data/
├── docs/
├── docker-compose.yml
├── .env.example
└── README.md
```

The team may adjust this structure, but ownership and public interfaces
must remain clear.

## 6. Git Branch and Merge Strategy

Use one shared monorepo with these branches:

``` text
main
integration
member-1-ingestion
member-2-rag-retrieval
member-3-memory-graph
member-4-discovery-frontend
```

### Workflow

1.  Create all four member branches from the same agreed `main`
    baseline.
2.  Each member works only on their assigned branch and owned modules.
3.  Commit and push small, reviewable changes regularly.
4.  Create a Pull Request from each member branch into `integration`.
5.  Review and test each PR before merging.
6.  Resolve integration conflicts on `integration`, not by directly
    changing `main`.
7.  Run module and end-to-end tests on the integrated application.
8.  Merge the verified `integration` branch into `main`.

### Shared-file ownership

Avoid independent edits to: - `backend/app/main.py` -
`backend/app/config.py` - `backend/app/llm/` (centralized Adaption LLM
service) - shared database configuration - common schemas and API
contracts - dependency/lock files (`backend/requirements.txt`) - Docker
Compose and deployment configuration

Member 1 should establish the initial scaffold and shared conventions.
Later members should add routers and services through documented
integration points. The integration lead coordinates changes to shared
files.

## 7. AI Coding Agent Workflow

Each member may use an AI coding agent in their own branch. Members
remain responsible for correctness and understanding.

1.  Clone the shared repository.
2.  Checkout the assigned member branch.
3.  Read `PROJECT_MASTER_PROMPT.md`, `PROJECT_CONTRACTS.md`,
    `SYSTEM_ARCHITECTURE.md` and this plan.
4.  Give the agent the common project context followed by that member's
    individual prompt.
5.  Ask the agent to inspect the repository and propose a file-level
    implementation plan before editing.
6.  Review its proposed files, interfaces and dependencies.
7.  Implement one feature at a time.
8.  Run formatting, type checks where applicable, unit tests and API
    tests.
9.  Review the diff and ensure no unrelated/shared files were changed.
10. Commit and push the work.
11. Prepare a handoff report describing completed work, APIs,
    environment variables, tests, limitations and integration steps.

### Common instructions for every agent

-   Work only on the assigned Git branch.
-   Respect folder ownership and shared contracts.
-   Do not overwrite or refactor unrelated modules.
-   Do not invent API fields or database structures.
-   Use mock data when a dependent module is unavailable.
-   Keep mock and real implementations behind the same interface.
-   Preserve document, chunk, project and organization identifiers.
-   Preserve source provenance and page references.
-   Never commit API keys, passwords or `.env` files, and never hardcode
    `ADAPTION_API_KEY` or other credentials.
-   Do not introduce separate LLM providers in individual modules; route
    all LLM calls through the centralized Adaption LLM service.
-   Update `backend/requirements.txt`, `.env.example` (including
    `ADAPTION_API_KEY` and `ADAPTION_MODEL`), documentation and tests
    when updating configuration or LLM provider dependencies.
-   Add tests for new behavior and failure cases.
-   Do not claim completion until tests have been run and results
    reported.
-   Ask for team approval before changing shared contracts or
    dependencies.

Maintain four separate member prompts in `MEMBER_TASKS/`. Each must
specify the assigned phases, features, owned folders, APIs, input/output
contracts, acceptance criteria and exclusions.

## 8. Integration Plan

Begin integration as soon as individual modules have testable
interfaces; do not wait until every feature is finished.

1.  **Foundation:** Confirm FastAPI starts, PostgreSQL connects and
    shared schemas are available.
2.  **Ingestion:** Upload a sample document and verify extracted chunks,
    metadata and Qdrant records.
3.  **RAG:** Query ingested content and verify grounded answers and
    source citations.
4.  **Memory:** Process source chunks and verify structured memories and
    source links.
5.  **Graph:** Verify entities and relationships are connected to the
    correct source records.
6.  **Discovery:** Submit a current issue and verify historical
    knowledge is retrieved, ranked and explained with citations.
7.  **Frontend:** Connect React screens to real APIs and verify
    success/error states.
8.  **End-to-end:** Run the complete workflow using a reproducible
    sample dataset.

### Expected end-to-end workflow

``` text
Upload organizational document
          |
          v
Parse, clean and chunk content
          |
          v
Generate embeddings and store chunks
          |
          v
User asks a natural-language question
          |
          v
Hybrid retrieval + reranking
          |
          v
Grounded answer with citations
          |
          v
Extract decisions, events, issues and solutions
          |
          v
Persist organizational memories
          |
          v
Connect entities and relationships in graph
          |
          v
New issue or project update arrives
          |
          v
Forgotten Knowledge Discovery
          |
          v
Rank historical knowledge and explain relevance
          |
          v
Display recommendations with original sources
```

## 9. Testing and Evaluation

### Module-level tests

  -----------------------------------------------------------------------
  Member                              Tests
  ----------------------------------- -----------------------------------
  Member 1                            File parsing, chunk boundaries,
                                      metadata preservation, embeddings,
                                      Qdrant storage, duplicate handling,
                                      centralized Adaption LLM service
                                      unit tests (config, env vars,
                                      mocked provider calls)

  Member 2                            Retrieval relevance, hybrid
                                      ranking, reranking, answer
                                      grounding, citation correctness,
                                      insufficient-evidence handling,
                                      LangChain + Adaption RAG
                                      integration tests

  Member 3                            Extraction accuracy, schema
                                      validation, entity resolution,
                                      relationship provenance, conflict
                                      detection

  Member 4                            Discovery relevance, explanation
                                      quality, citation links, frontend
                                      API states and user flows
  -----------------------------------------------------------------------

### Retrieval and AI evaluation

Build a representative evaluation set of organizational questions and
expected source documents. Measure where appropriate: - Precision@K -
Recall@K - Mean Reciprocal Rank (MRR) - NDCG@K - Citation accuracy -
Answer faithfulness/groundedness - Memory extraction accuracy - Entity
and relationship accuracy - Forgotten Knowledge recommendation relevance

Record the dataset, method and results so the team can explain how the
system was evaluated.

### Reliability and security tests

-   Verify organization/project access boundaries.
-   Ensure unauthorized documents are never included in LLM context.
-   Validate uploaded file types and sizes.
-   Handle malformed documents and failed model/API calls.
-   Test missing or insufficient evidence.
-   Avoid exposing secrets in logs or responses.
-   Verify citations point to real source records.

## 10. Deployment and Demonstration

The project requires at least one functional component deployed to cloud
infrastructure.

1.  Containerize services with Docker.
2.  Configure production environment variables and secrets.
3.  Deploy at least one functional component to the selected cloud
    platform.
4.  Configure database and service connectivity securely.
5.  Verify deployed APIs and frontend integration.
6.  Document architecture, reliability, scalability and cost
    considerations.
7.  Prepare a reproducible demo dataset and walkthrough.

Verify the deployed component using the actual demo workflow, not only a
local demonstration.

## 11. Definition of Done

A phase is complete only when: - Its agreed functionality is
implemented. - Inputs and outputs follow `PROJECT_CONTRACTS.md`. - Unit
tests pass. - API behavior is documented and testable. - Errors and
missing-data cases are handled. - No secrets are committed. - The module
runs using documented setup instructions. - The member provides a
handoff report. - The code is reviewed and merged into `integration`.

The project is ready for final release only when: - All four modules are
integrated. - Mock dependencies have been replaced where real services
are available. - End-to-end tests pass. - Source citations and access
controls are verified. - Forgotten Knowledge Discovery works on the
sample dataset. - The deployed component is functional. - Architecture,
AI evaluation and demo documentation are complete.

## 12. Team Coordination

Assign one person as the **Integration Lead**. This person maintains
shared contracts and architecture documents, reviews changes to common
schemas and dependencies, coordinates PRs into `integration`, tracks
blockers and ensures tests run before release to `main`.

Each member owns their two phases and module implementation. All members
participate in integration testing, security review, deployment and the
final demonstration.

## 13. Final Recommendation

Use **parallel development + contract-first design + mock data +
AI-assisted implementation + controlled integration + end-to-end
evaluation**.

This allows all four members to progress simultaneously without waiting
for unfinished modules. Shared contracts keep implementations
compatible; tests and integration checks establish whether the complete
application works correctly.

Prioritize a reliable end-to-end prototype first. Add advanced
retrieval, graph intelligence and analytics incrementally and evaluate
their value rather than implementing techniques only for technology
coverage.

# TRIVORA / Project Echo — Organizational Knowledge Retrieval & Meeting Intelligence

Project Echo ingests organizational knowledge across **PDF, DOCX, PPTX**, structured enterprise sources (**Emails, Slack, Meeting Transcripts, Project Docs, GitHub Discussions, Jira/Linear Tickets, Confluence KB**), and **Meeting Audio** (`.wav`, `.mp3`, `.m4a`, etc.).

FastAPI exposes the document, enterprise RAG, meeting intelligence, and evaluation APIs; PostgreSQL or SQLite stores source artifacts, metadata, and meetings; Qdrant (remote or local disk) or FAISS stores project-scoped embeddings paired with a BM25 lexical index and Reciprocal Rank Fusion (RRF).

## Quickstart (Zero-Setup Local Mode)

Use Python 3.12 or newer and install the backend dependencies before running the API.

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# LOCAL_MODE=true uses SQLite + local disk Qdrant/FAISS automatically
python -m app.manage init-db
python -m app.manage provision-project org_demo project_echo
python -m uvicorn app.main:app --reload
```

In a second terminal, launch the interactive Streamlit demo UI:

```powershell
python -m streamlit run ui/streamlit_app.py
```

Swagger API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

## Run ingestion with PostgreSQL, Qdrant, and Sentence Transformers

Set `LOCAL_MODE=false`, `VECTOR_BACKEND=qdrant`, and `EMBEDDING_BACKEND=sentence_transformers` in `.env`. These settings select the Phase 1 and 2 stack explicitly. Use an existing PostgreSQL database and Qdrant server or start local services with Docker Compose.

```powershell
docker compose up -d --wait
python -m app.manage init-db
python -m app.manage provision-project org_demo project_echo
python -m uvicorn app.main:app --reload
```

`init-db` creates missing tables for the initial schema and can run repeatedly. Use a model ID or a local model directory in `EMBEDDING_MODEL`. Set `EMBEDDING_DIMENSION` to the model output size. When changing models, use a separate Qdrant collection and reindex stored sources so query and document vectors share the same embedding space. Qdrant creates the collection and payload indexes on first use. Upload and reindex are synchronous. Scanned PDFs need an existing text layer. The Compose services bind to loopback and use demo credentials. Deployments serving untrusted users need an authenticated access layer that authorizes the requested organization and project.

### Verify the ingestion workflow

Use Swagger or upload a PDF from the current directory. Replace `report.pdf` with a local PDF, DOCX, or PPTX file.

```powershell
curl.exe -X POST http://localhost:8000/api/v1/documents/upload `
  -F "organization_id=org_demo" -F "project_id=project_echo" `
  -F "knowledge_type=technical_report" -F "file=@report.pdf"
curl.exe "http://localhost:8000/api/v1/documents?organization_id=org_demo&project_id=project_echo"
```

An indexed response includes the document UUID and chunk count. Use that UUID when fetching status or listing chunks through the Python retrieval interface. [API contracts](PROJECT_CONTRACTS.md) · [Ingestion handoff](docs/HANDOFF.md) · [Sample chunks](samples/chunks.json)

## Datasets & CLI Pipeline

1. **Prepare coherent 4,000-document `EnterpriseRAG-Bench` subset + `AMI` + `QMSum`**:
   ```powershell
   python -m app.cli prepare-datasets
   ```
   Selects a reference-preserving subset targeting 1,000 emails, 2,000 Slack messages, 100 meeting transcripts, 300 project docs, 300 technical discussions, 200 tickets, and 100 KB articles.
2. **Ingest EnterpriseRAG-Bench subset (or built-in demo corpus with `--demo`)**:
   ```powershell
   python -m app.cli ingest-enterprise
   ```
3. **Ingest AMI Meeting Corpus & extract meeting intelligence**:
   ```powershell
   python -m app.cli ingest-ami --limit 10
   ```
4. **Run Evaluation (`EnterpriseRAG-Bench` + `QMSum` + `AMI`)**:
   ```powershell
   python -m app.cli evaluate --benchmark all --max-questions 50
   ```
   Saves JSON and Markdown reports to `data/reports/eval_report.json` and `data/reports/eval_report.md`.

## Key API Endpoints

- **Document Lifecycle** (`/api/v1/documents`): `POST /upload`, `GET`, `GET /{id}`, `GET /{id}/status`, `POST /{id}/reindex`, `DELETE /{id}` (see [docs/HANDOFF.md](docs/HANDOFF.md)).
- **Enterprise Knowledge** (`/api/v1/enterprise`): `POST /ingest`, `POST /load-demo`, `GET /stats`.
- **Hybrid Retrieval & Q&A**: `POST /api/v1/retrieval/search`, `POST /api/v1/qa/ask`.
- **Meeting Intelligence & Audio**: `POST /api/v1/meetings/analyze`, `POST /api/v1/meetings/transcribe-audio`, `GET /api/v1/meetings`, `GET /api/v1/meetings/{id}`.
- **Evaluation**: `POST /api/v1/eval/run`, `GET /api/v1/eval/latest`.

## Run Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q -rs --basetemp=.pytest_tmp -p no:cacheprovider
```

For PostgreSQL integration tests, set `ECHO_TEST_DATABASE_URL` to a disposable PostgreSQL database. The test role needs permission to create schemas. Tests create and remove their own schemas. Qdrant integration tests run in memory and require no server.

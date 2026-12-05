# Project Echo --- Backend (Member 2 RAG & Advanced Retrieval)

AI-Powered Organizational Memory System implementing Phase 3 (Core RAG) and Phase 4 (Advanced Retrieval) using **Adaption** as the mandatory LLM provider.

## Key Capabilities

- **Centralized Adaption LLM Service** (`backend/app/llm/`): Official `adaption` SDK client + LangChain `BaseChatModel` wrapper (`AdaptionChatModel`), reading `ADAPTION_API_KEY` and `ADAPTION_MODEL` from environment variables.
- **Hugging Face Query Embeddings** (`backend/app/rag/embeddings.py`): `sentence-transformers/all-MiniLM-L6-v2` (384-dim, normalized, singleton-cached).
- **Advanced Retrieval Pipeline** (`backend/app/retrieval/`):
  - Qdrant dense semantic retrieval with mandatory `organization_id` and `project_id` metadata filters
  - BM25 sparse keyword retrieval
  - Hybrid fusion with Reciprocal Rank Fusion (RRF) and deduplication
  - Cross-encoder reranking with `BAAI/bge-reranker-v2-m3`
  - Maximal Marginal Relevance (MMR) diversity selection
  - Contextual compression preserving source attribution
- **Query Processing & Multi-Turn Isolation** (`backend/app/rag/`): Adaption-backed query rewriting, bounded query expansion, citation attribution, insufficient-evidence handling, and org/project-isolated conversation history.
- **FastAPI Endpoints** (`backend/app/api/rag.py`):
  - `POST /api/v1/rag/query`
  - `POST /api/v1/rag/conversations`
  - `GET /api/v1/rag/conversations/{conversation_id}`
  - `GET /api/v1/rag/health`

## Setup

1. Create and activate a Python virtual environment, then install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   ```

2. Configure environment variables:

   ```powershell
   Copy-Item .env.example .env
   ```

   Set `ADAPTION_API_KEY` and `ADAPTION_MODEL` (and `QDRANT_URL` / `QDRANT_COLLECTION` when running against Qdrant). Never commit `.env`.

3. Run the FastAPI server from `backend/`:

   ```powershell
   cd backend
   uvicorn app.main:app --reload
   ```

   Swagger UI is available at `http://localhost:8000/docs`.

4. Run tests and retrieval evaluation:

   ```powershell
   .\.venv\Scripts\python.exe -m pytest backend\tests -v
   .\.venv\Scripts\python.exe backend\tests\eval_rag.py
   ```

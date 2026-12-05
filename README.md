# Project Echo --- Organizational Memory System

AI-Powered Organizational Memory System integrating Knowledge Ingestion, Adaption-powered RAG & Advanced Retrieval, Organizational Memory & Knowledge Graph, and Forgotten Knowledge Discovery.

## Architecture Overview

- **Backend (`backend/app/`)**: FastAPI + SQLAlchemy (PostgreSQL with local SQLite dev fallback) + Qdrant (`echo_chunks`) + Neo4j
- **Mandatory LLM Provider**: **Adaption** (`ADAPTION_API_KEY`, `ADAPTION_MODEL`) via centralized `backend/app/llm/`
- **Canonical Embeddings**: Hugging Face `sentence-transformers/all-MiniLM-L6-v2` (384-dim, normalized)
- **Reranker**: `BAAI/bge-reranker-v2-m3`
- **Existing Demo UI**: Streamlit (`ui/streamlit_app.py`) *(React + Tailwind frontend is not yet implemented on the member branches)*

## Setup & Running

1. Install Python dependencies inside a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   ```

2. Configure environment variables:

   ```powershell
   Copy-Item .env.example .env
   ```

   Set `ADAPTION_API_KEY` and `ADAPTION_MODEL` (plus `DATABASE_URL`, `QDRANT_URL`, `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, or `LOCAL_MODE=true` for local SQLite/Qdrant dev). Never commit `.env`.

3. Start the integrated FastAPI server (from `backend/`):

   ```powershell
   cd backend
   uvicorn app.main:app --reload
   ```

   Swagger UI: `http://localhost:8000/docs`

4. Run the Streamlit demo UI (optional):

   ```powershell
   streamlit run ui/streamlit_app.py
   ```

5. Run tests:

   ```powershell
   .\.venv\Scripts\python.exe -m pytest backend\tests -v
   ```

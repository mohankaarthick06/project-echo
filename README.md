# Project Echo --- Organizational Memory System

AI-Powered Organizational Memory System integrating Knowledge Ingestion, Adaption-powered RAG & Advanced Retrieval, Organizational Memory & Knowledge Graph, and Forgotten Knowledge Discovery.

## Architecture Overview

- **Backend (`backend/app/`)**: FastAPI + SQLAlchemy (PostgreSQL with local SQLite dev fallback) + Qdrant (`echo_chunks`) + Neo4j
- **Mandatory LLM Provider**: **Adaption** (`ADAPTION_API_KEY`, `ADAPTION_MODEL`) via centralized `backend/app/llm/`
- **Canonical Embeddings**: Hugging Face `sentence-transformers/all-MiniLM-L6-v2` (384-dim, normalized)
- **Reranker**: `BAAI/bge-reranker-v2-m3`
- **Web interfaces**: React and Tailwind (`frontend/`) and the Streamlit demo (`ui/streamlit_app.py`)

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

3. Start the integrated FastAPI server from the repository root so it loads the configured `.env`:

   ```powershell
   python -m uvicorn app.main:app --app-dir backend --reload
   ```

   Swagger UI: `http://localhost:8000/docs`

4. Start the React interface in another terminal:

   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

   Open `http://localhost:5173`. For the optional Streamlit demo, run this from the repository root:

   ```powershell
   streamlit run ui/streamlit_app.py
   ```

   For offline speech transcription on Windows, install the optional decoder in the backend environment:

   ```powershell
   python -m pip install faster-whisper "av==14.4.0"
   ```

   Set `STT_PROVIDER=faster_whisper` in `.env` and restart the API. The first recording downloads the configured Whisper model. Without a decoder, the local fallback records audio metadata.

5. Run tests:

   ```powershell
   .\.venv\Scripts\python.exe -m pytest backend\tests -v
   ```

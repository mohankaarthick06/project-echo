# Member 2 Handoff --- RAG & Advanced Retrieval

## Implemented Scope
- **Phase 3 (Core RAG):** Grounded QA chain, citation formatting, insufficient-evidence detection, org/project-isolated multi-turn conversations, and centralized Adaption + LangChain integration.
- **Phase 4 (Advanced Retrieval):** Qdrant semantic retrieval, BM25 keyword retrieval, RRF hybrid fusion, `BAAI/bge-reranker-v2-m3` cross-encoder reranking, Adaption query rewriting & bounded expansion, MMR diversity selection, and contextual compression.

## Shared Interfaces & Integration Points

1. **Centralized LLM Service (`backend/app/llm/`)**
   - `get_llm_service()` returns the singleton `LLMService` backed by `AdaptionClientWrapper` (`ADAPTION_API_KEY`, `ADAPTION_MODEL`) and `AdaptionChatModel`.
   - Member 3 and Member 4 should import `get_llm_service()` rather than instantiating separate LLM clients.

2. **Embedding Service (`backend/app/rag/embeddings.py`)**
   - `EmbeddingProvider` protocol and `get_embedding_service()` (`sentence-transformers/all-MiniLM-L6-v2`, 384 dims, `normalize_embeddings=True`).
   - Compatible with Member 1's Qdrant vector configuration (`Cosine` distance, 384 dimensions).

3. **Retrieval Contracts (`backend/app/retrieval/interfaces.py`)**
   - `RetrievedChunk` accepts both `filename` and Member 1's `source_name` payload field and exposes `.to_citation()`.
   - `QdrantSemanticRetriever` and `QdrantChunkRepository` filter strictly on `organization_id` and `project_id` (plus optional `knowledge_type`).
   - For Member 4 (Discovery): call `RAGServiceContainer.hybrid_retriever.retrieve(...)` or `RAGPipeline.run(...)`.

4. **Shared Scaffold Note**
   - Because Member 1's foundation scaffold was not yet present on `member_2`, minimal `backend/app/config.py`, `backend/app/main.py`, `backend/app/schemas/rag.py`, `backend/requirements.txt`, `.env.example`, and `README.md` were added so the service and test suite run standalone. Coordinate with the Integration Lead before merging into `integration`.

## Required Environment Variables
- `ADAPTION_API_KEY` (required for live LLM calls)
- `ADAPTION_MODEL` (required for live LLM calls)
- `QDRANT_URL` (default `http://localhost:6333`)
- `QDRANT_COLLECTION` (default `project_echo_chunks`)
- `EMBEDDING_MODEL` (default `sentence-transformers/all-MiniLM-L6-v2`)
- `RERANKER_MODEL` (default `BAAI/bge-reranker-v2-m3`)

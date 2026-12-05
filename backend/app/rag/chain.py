"""End-to-end Phase 3 & Phase 4 RAG pipeline orchestrating retrieval and Adaption generation."""

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings, get_settings
from app.llm.service import LLMService
from app.rag.conversation import InMemoryConversationStore
from app.rag.embeddings import EmbeddingProvider
from app.rag.prompts import RAG_QA_PROMPT, format_context_blocks
from app.rag.query_processor import QueryProcessor
from app.retrieval.compression import ContextualCompressor
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.interfaces import RetrievedChunk
from app.retrieval.mmr import MMRSelector
from app.retrieval.reranker import RerankerProtocol
from app.schemas.rag import Citation, RAGQueryRequest, RAGQueryResponse

logger = logging.getLogger(__name__)

INSUFFICIENT_EVIDENCE_MESSAGE = (
    "Insufficient evidence in the available organizational records for this project "
    "to answer the question reliably."
)


class RAGPipeline:
    """Coordinates query processing, hybrid retrieval, reranking, MMR, compression, and Adaption QA."""

    def __init__(
        self,
        llm_service: LLMService,
        embedding_provider: EmbeddingProvider,
        hybrid_retriever: HybridRetriever,
        reranker: RerankerProtocol | None = None,
        mmr_selector: MMRSelector | None = None,
        compressor: ContextualCompressor | None = None,
        query_processor: QueryProcessor | None = None,
        conversation_store: InMemoryConversationStore | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._llm = llm_service
        self._embeddings = embedding_provider
        self._retriever = hybrid_retriever
        self._reranker = reranker
        self._mmr = mmr_selector or MMRSelector(
            embedding_provider=embedding_provider,
            lambda_mult=self._settings.RAG_MMR_LAMBDA,
        )
        self._compressor = compressor or ContextualCompressor()
        self._query_processor = query_processor or QueryProcessor(llm_service=llm_service)
        self._conversations = conversation_store or InMemoryConversationStore()

    @property
    def conversation_store(self) -> InMemoryConversationStore:
        return self._conversations

    def run(self, request: RAGQueryRequest) -> RAGQueryResponse:
        """Execute the full RAG workflow scoped strictly to organization_id and project_id."""
        if not request.organization_id.strip() or not request.project_id.strip():
            raise ValueError("organization_id and project_id are required.")

        conversation = self._conversations.get_or_create(
            conversation_id=request.conversation_id,
            organization_id=request.organization_id,
            project_id=request.project_id,
        )
        prior_turns = list(conversation.turns[-self._settings.RAG_MAX_HISTORY_TURNS :])

        use_rewrite = (
            request.enable_query_rewriting
            if request.enable_query_rewriting is not None
            else self._settings.RAG_ENABLE_QUERY_REWRITING
        )
        use_expansion = (
            request.enable_query_expansion
            if request.enable_query_expansion is not None
            else self._settings.RAG_ENABLE_QUERY_EXPANSION
        )
        use_reranking = (
            request.enable_reranking
            if request.enable_reranking is not None
            else (self._reranker is not None)
        )
        use_mmr = (
            request.enable_mmr
            if request.enable_mmr is not None
            else True
        )
        use_compression = (
            request.enable_compression
            if request.enable_compression is not None
            else self._settings.RAG_ENABLE_COMPRESSION
        )

        search_query = (
            self._query_processor.rewrite(request.query, history=prior_turns)
            if use_rewrite
            else request.query.strip()
        )
        rewritten_query = (
            search_query if search_query != request.query.strip() else None
        )

        expanded_queries = (
            self._query_processor.expand(search_query) if use_expansion else []
        )

        hybrid_k = request.top_k or self._settings.RAG_HYBRID_TOP_K
        candidates = self._retriever.retrieve(
            query=search_query,
            organization_id=request.organization_id,
            project_id=request.project_id,
            top_k=hybrid_k,
            knowledge_types=request.knowledge_types,
            extra_queries=expanded_queries,
            **({"document_ids": request.document_ids} if request.document_ids else {}),
        )

        # Defense-in-depth tenant isolation before any reranking or LLM exposure
        candidates = [
            chunk
            for chunk in candidates
            if chunk.organization_id == request.organization_id
            and chunk.project_id == request.project_id
            and (not request.document_ids or chunk.document_id in request.document_ids)
        ]

        if not candidates:
            return self._record_insufficient_evidence(
                request=request,
                conversation_id=conversation.conversation_id,
                rewritten_query=rewritten_query,
                expanded_queries=expanded_queries,
                stage_counts={"hybrid_candidates": 0, "final_chunks": 0},
            )

        rerank_k = min(
            request.top_k or self._settings.RAG_RERANK_TOP_K,
            len(candidates),
        )
        if use_reranking and self._reranker is not None:
            reranked = self._reranker.rerank(
                query=search_query,
                chunks=candidates,
                top_k=rerank_k,
            )
        else:
            reranked = candidates[:rerank_k]

        mmr_k = min(request.top_k or self._settings.RAG_MMR_TOP_K, len(reranked))
        selected = (
            self._mmr.select(query=search_query, chunks=reranked, top_k=mmr_k)
            if use_mmr and len(reranked) > 1
            else reranked[:mmr_k]
        )

        final_chunks = (
            self._compressor.compress(query=search_query, chunks=selected)
            if use_compression
            else selected
        )

        if not final_chunks:
            return self._record_insufficient_evidence(
                request=request,
                conversation_id=conversation.conversation_id,
                rewritten_query=rewritten_query,
                expanded_queries=expanded_queries,
                stage_counts={
                    "hybrid_candidates": len(candidates),
                    "reranked": len(reranked),
                    "final_chunks": 0,
                },
            )

        context_str = format_context_blocks(final_chunks)
        lc_history = self._llm.turns_to_langchain_history(prior_turns)

        answer = self._llm.invoke_prompt(
            RAG_QA_PROMPT,
            {
                "history": lc_history,
                "context": context_str,
                "question": request.query.strip(),
            },
            temperature=0.1,
        )

        insufficient = self._looks_insufficient(answer)
        citations: list[Citation] = (
            [] if insufficient else [chunk.to_citation() for chunk in final_chunks]
        )

        self._conversations.append_turn(
            conversation_id=conversation.conversation_id,
            organization_id=request.organization_id,
            project_id=request.project_id,
            role="user",
            content=request.query.strip(),
            document_ids=request.document_ids,
        )
        self._conversations.append_turn(
            conversation_id=conversation.conversation_id,
            organization_id=request.organization_id,
            project_id=request.project_id,
            role="assistant",
            content=answer,
            citations=citations,
        )

        retrieval_metadata: dict[str, Any] = {
            "hybrid_candidates": len(candidates),
            "reranked_chunks": len(reranked),
            "final_chunks": len(final_chunks),
            "reranking_applied": bool(use_reranking and self._reranker is not None),
            "mmr_applied": bool(use_mmr and len(reranked) > 1),
            "compression_applied": bool(use_compression),
        }

        return RAGQueryResponse(
            answer=answer,
            citations=citations,
            conversation_id=conversation.conversation_id,
            insufficient_evidence=insufficient,
            rewritten_query=rewritten_query,
            expanded_queries=expanded_queries,
            retrieval_metadata=retrieval_metadata,
        )

    def _record_insufficient_evidence(
        self,
        request: RAGQueryRequest,
        conversation_id: str,
        rewritten_query: str | None,
        expanded_queries: list[str],
        stage_counts: dict[str, int],
    ) -> RAGQueryResponse:
        self._conversations.append_turn(
            conversation_id=conversation_id,
            organization_id=request.organization_id,
            project_id=request.project_id,
            role="user",
            content=request.query.strip(),
            document_ids=request.document_ids,
        )
        self._conversations.append_turn(
            conversation_id=conversation_id,
            organization_id=request.organization_id,
            project_id=request.project_id,
            role="assistant",
            content=INSUFFICIENT_EVIDENCE_MESSAGE,
            citations=[],
        )
        return RAGQueryResponse(
            answer=INSUFFICIENT_EVIDENCE_MESSAGE,
            citations=[],
            conversation_id=conversation_id,
            insufficient_evidence=True,
            rewritten_query=rewritten_query,
            expanded_queries=expanded_queries,
            retrieval_metadata=stage_counts,
        )

    @staticmethod
    def _looks_insufficient(answer: str) -> bool:
        lowered = answer.lower()
        return (
            "insufficient evidence" in lowered
            or "not contain enough information" in lowered
            or "no relevant information in the provided" in lowered
        )

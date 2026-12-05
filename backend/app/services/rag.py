"""Grounded organizational Q&A service using Adaption LLM and hybrid retrieval."""

import re
import time

from app.schemas import AskRequest, AskResponse, CitationOut, RetrievedChunkOut, SearchRequest
from app.services.bm25 import tokenize
from app.services.llm import LLMService
from app.services.retrieval import HybridRetrievalService

_SYSTEM_PROMPT = """You are Project Echo (TRIVORA), an organizational knowledge assistant.
Answer the user's question strictly using ONLY the provided evidence snippets.
Rules:
1. Cite evidence inline using bracketed numbers like [1], [2].
2. Be thorough and include all relevant facts, names, dates, and decisions found in the snippets.
3. If snippets contain conflicting information across sources or dates, explicitly point out both claims and their sources.
4. If the provided snippets do not contain enough information to answer the question, reply clearly:
   "Insufficient information in the retrieved organizational knowledge base to answer this question."
Do not invent facts beyond the provided context."""


_QUESTION_WORDS = frozenset({
    "what", "when", "where", "who", "whom", "whose", "which", "why", "how",
    "did", "does", "do", "can", "could", "would", "should", "will", "about",
})


def _overlap_ratio(query: str, chunks: list[RetrievedChunkOut]) -> float:
    q_terms = {t for t in tokenize(query) if t not in _QUESTION_WORDS}
    if not q_terms or not chunks:
        return 0.0
    combined = " ".join(c.chunk.content for c in chunks[:5])
    c_terms = set(tokenize(combined))
    return len(q_terms & c_terms) / len(q_terms)


def _detect_conflicts(chunks: list[RetrievedChunkOut]) -> tuple[bool, list[str]]:
    """Heuristic check for potential numeric/date/status conflicts across sources."""
    if len(chunks) < 2:
        return False, []
    notes: list[str] = []
    doc_values: list[tuple[str, set[str]]] = []
    for item in chunks[:5]:
        nums = set(
            re.findall(
                r"(?:\$\d[\d,.]*[kmb]?|\d+(?:\.\d+)?%|\b20\d{2}-\d{2}-\d{2}\b)",
                item.chunk.content.lower(),
            )
        )
        if nums:
            label = item.title or item.chunk.source_name
            doc_values.append((label, nums))
    if len(doc_values) >= 2:
        all_nums = [v for _, s in doc_values for v in s]
        if len(set(all_nums)) >= 2 and any(
            doc_values[0][1] != vals for _, vals in doc_values[1:]
        ):
            joined = " ".join(c.chunk.content.lower() for c in chunks[:5])
            if any(
                marker in joined
                for marker in (
                    "updated", "instead", "changed", "however",
                    "deprecated", "replaced", "cancelled", "postponed", "disagree",
                )
            ):
                notes.append(
                    f"Multiple values or updates detected across sources ({doc_values[0][0]} vs {doc_values[1][0]})."
                )
    return bool(notes), notes


class RAGService:
    """Grounded organizational Q&A service powered by centralized Adaption LLM."""

    def __init__(self, retrieval: HybridRetrievalService, llm: LLMService):
        self.retrieval = retrieval
        self.llm = llm

    def ask(self, req: AskRequest) -> AskResponse:
        t0 = time.perf_counter()
        search_res = self.retrieval.search(SearchRequest(
            organization_id=req.organization_id,
            project_id=req.project_id,
            query=req.question,
            top_k=req.top_k,
            knowledge_types=req.knowledge_types,
            source_types=req.source_types,
            document_id=req.document_id,
            expand_references=req.expand_references,
            mode="hybrid",
        ))
        chunks = search_res.results

        if not chunks:
            return AskResponse(
                question=req.question,
                answer="Insufficient information in the retrieved organizational knowledge base to answer this question.",
                confidence=0.0,
                abstained=True,
                llm_provider=self.llm.provider,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        top_dense = max(c.dense_score for c in chunks)
        top_bm25 = max(c.bm25_score for c in chunks)
        term_overlap = _overlap_ratio(req.question, chunks)
        low_evidence = (term_overlap < 0.28 and top_dense < 0.50) or (top_dense < 0.22 and top_bm25 < 0.5)

        if low_evidence:
            return AskResponse(
                question=req.question,
                answer="Insufficient information in the retrieved organizational knowledge base to answer this question.",
                confidence=round(max(top_dense, 0.0), 3),
                abstained=True,
                retrieved_chunks=chunks,
                llm_provider=self.llm.provider,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        conflicts, conflict_notes = _detect_conflicts(chunks)

        citations = [
            CitationOut(
                index=idx,
                chunk_id=item.chunk.chunk_id,
                document_id=item.chunk.document_id,
                external_doc_id=item.external_doc_id,
                source_name=item.chunk.source_name,
                source_type=item.source_type,
                knowledge_type=item.chunk.knowledge_type,
                title=item.title or item.chunk.source_name,
                page_number=item.chunk.page_number,
                score=item.score,
                excerpt=item.chunk.content[:240],
            )
            for idx, item in enumerate(chunks, start=1)
        ]

        context_blocks = []
        for idx, item in enumerate(chunks, start=1):
            meta_line = f"[{idx}] Source: {item.title or item.chunk.source_name} | Type: {item.source_type}/{item.chunk.knowledge_type}"
            if item.author:
                meta_line += f" | Author: {item.author}"
            if item.timestamp:
                meta_line += f" | Date: {item.timestamp}"
            context_blocks.append(f"{meta_line}\n{item.chunk.content}")

        user_prompt = (
            f"Question: {req.question}\n\n"
            f"Retrieved Evidence:\n" + "\n\n---\n\n".join(context_blocks)
        )
        # Strictly requires Adaption configuration; raises AppError(503) if unset
        answer = self.llm.generate_text(_SYSTEM_PROMPT, user_prompt, temperature=0.1, max_tokens=900)
        abstained = "insufficient information" in answer.lower() and len(answer) < 220

        confidence = min(1.0, round(0.45 * max(top_dense, 0.0) + 0.55 * min(term_overlap * 1.4, 1.0), 3))
        return AskResponse(
            question=req.question,
            answer=answer,
            confidence=confidence,
            abstained=abstained,
            conflicts_detected=conflicts,
            conflict_notes=conflict_notes,
            citations=citations,
            retrieved_chunks=chunks,
            llm_provider=self.llm.provider,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

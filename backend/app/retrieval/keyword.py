"""BM25 keyword retrieval preserving source metadata and org/project isolation."""

from __future__ import annotations

import re
from rank_bm25 import BM25Okapi

from app.retrieval.interfaces import ChunkRepositoryProtocol, RetrievedChunk

_TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_]+")


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer for BM25 indexing and querying."""
    return _TOKEN_PATTERN.findall(text.lower())


class BM25KeywordRetriever:
    """Sparse BM25 retriever scoped to organization_id and project_id."""

    def __init__(self, chunk_repository: ChunkRepositoryProtocol) -> None:
        self._chunk_repository = chunk_repository

    def retrieve(
        self,
        query: str,
        organization_id: str,
        project_id: str,
        top_k: int = 10,
        knowledge_types: list[str] | None = None,
        document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve top-k chunks via BM25 keyword matching within access boundaries."""
        if not query or not query.strip() or top_k <= 0:
            return []

        scoped_chunks = self._chunk_repository.list_chunks(
            organization_id=organization_id,
            project_id=project_id,
            knowledge_types=knowledge_types,
            **({"document_ids": document_ids} if document_ids else {}),
        )
        if not scoped_chunks:
            return []

        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        corpus_tokens = [tokenize(chunk.content) for chunk in scoped_chunks]
        bm25 = BM25Okapi(corpus_tokens)
        # On very small corpora (e.g. <= 4 chunks), terms in >=50% of chunks get IDF <= 0.
        # Floor positive-corpus-frequency IDFs so exact keyword matches remain retrievable.
        for term, idf_val in list(bm25.idf.items()):
            if idf_val <= 0.0:
                bm25.idf[term] = 0.1
        raw_scores = bm25.get_scores(query_tokens)

        scored: list[tuple[float, RetrievedChunk]] = []
        for chunk, score in zip(scoped_chunks, raw_scores):
            numeric_score = float(score)
            if numeric_score <= 0.0:
                continue
            item = chunk.model_copy(deep=True)
            item.score = numeric_score
            item.retrieval_method = "bm25"
            scored.append((numeric_score, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:top_k]]

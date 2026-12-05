"""Contextual compression preserving all source provenance and citation metadata."""

from __future__ import annotations

import re

from app.retrieval.interfaces import RetrievedChunk
from app.retrieval.keyword import tokenize

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


class ContextualCompressor:
    """Extracts the most query-relevant sentences from retrieved chunks without altering attribution."""

    def __init__(self, max_sentences_per_chunk: int = 3, min_score_ratio: float = 0.0) -> None:
        self._max_sentences = max_sentences_per_chunk
        self._min_score_ratio = min_score_ratio

    def compress(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        """Compress each chunk's content while preserving document_id, chunk_id, filename, page_number."""
        if not chunks:
            return []

        query_terms = set(tokenize(query))
        compressed: list[RetrievedChunk] = []

        for chunk in chunks:
            item = chunk.model_copy(deep=True)
            sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(chunk.content) if s.strip()]
            if not sentences or len(sentences) <= self._max_sentences or not query_terms:
                if item.excerpt is None:
                    item.excerpt = item.content[:240].strip()
                compressed.append(item)
                continue

            scored_sentences: list[tuple[int, float, str]] = []
            for pos, sentence in enumerate(sentences):
                sent_tokens = set(tokenize(sentence))
                overlap = len(query_terms & sent_tokens)
                density = overlap / max(len(query_terms), 1)
                scored_sentences.append((pos, density, sentence))

            ranked = sorted(scored_sentences, key=lambda x: (x[1], -x[0]), reverse=True)
            chosen = [entry for entry in ranked[: self._max_sentences] if entry[1] > self._min_score_ratio]
            if not chosen:
                chosen = scored_sentences[: self._max_sentences]

            # Restore original document sentence order for readability
            chosen.sort(key=lambda x: x[0])
            compressed_text = " ".join(entry[2] for entry in chosen)

            item.metadata = {
                **item.metadata,
                "compressed": True,
                "original_length": len(chunk.content),
                "compressed_length": len(compressed_text),
            }
            item.excerpt = compressed_text[:240].strip()
            item.content = compressed_text
            compressed.append(item)

        return compressed

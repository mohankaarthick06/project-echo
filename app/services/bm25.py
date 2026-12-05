from collections import Counter, defaultdict
from collections.abc import Sequence
from math import log
import re
from threading import RLock

from app.schemas import Chunk, ChunkMatch

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "in", "is", "it", "of", "on", "or", "that", "the", "to", "was", "were", "will", "with",
})


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in _STOPWORDS] or tokens


class _ScopeIndex:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.chunks: dict[str, Chunk] = {}
        self.doc_freqs: dict[str, int] = defaultdict(int)
        self.term_freqs: dict[str, Counter[str]] = {}
        self.doc_lengths: dict[str, int] = {}
        self.postings: dict[str, set[str]] = defaultdict(set)
        self.total_len: int = 0

    def add(self, chunk: Chunk) -> None:
        if chunk.chunk_id in self.chunks:
            self.remove(chunk.chunk_id)
        tokens = tokenize(f"{chunk.source_name} {chunk.knowledge_type} {chunk.content}")
        tf = Counter(tokens)
        self.chunks[chunk.chunk_id] = chunk
        self.term_freqs[chunk.chunk_id] = tf
        self.doc_lengths[chunk.chunk_id] = len(tokens)
        self.total_len += len(tokens)
        for term in tf:
            self.doc_freqs[term] += 1
            self.postings[term].add(chunk.chunk_id)

    def remove(self, chunk_id: str) -> None:
        if chunk_id not in self.chunks:
            return
        tf = self.term_freqs.pop(chunk_id)
        self.total_len -= self.doc_lengths.pop(chunk_id)
        del self.chunks[chunk_id]
        for term in tf:
            self.postings[term].discard(chunk_id)
            self.doc_freqs[term] -= 1
            if self.doc_freqs[term] <= 0:
                del self.doc_freqs[term]
                self.postings.pop(term, None)

    def remove_document(self, document_id: str) -> None:
        ids = [cid for cid, c in self.chunks.items() if c.document_id == document_id]
        for cid in ids:
            self.remove(cid)

    def search(self, query: str, *, document_id: str | None = None,
               knowledge_types: Sequence[str] | None = None, limit: int = 10) -> list[ChunkMatch]:
        n_docs = len(self.chunks)
        if n_docs == 0:
            return []
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        avgdl = max(self.total_len / n_docs, 1.0)
        kt_set = set(knowledge_types) if knowledge_types else None

        candidate_ids: set[str] = set()
        for term in q_tokens:
            candidate_ids.update(self.postings.get(term, ()))
        if not candidate_ids:
            return []

        scores: list[tuple[float, str]] = []
        for cid in candidate_ids:
            chunk = self.chunks[cid]
            if document_id is not None and chunk.document_id != document_id:
                continue
            if kt_set is not None and chunk.knowledge_type not in kt_set:
                continue
            tf_map = self.term_freqs[cid]
            dl = self.doc_lengths[cid]
            score = 0.0
            for term in q_tokens:
                df = self.doc_freqs.get(term, 0)
                if df == 0:
                    continue
                tf = tf_map.get(term, 0)
                if tf == 0:
                    continue
                idf = log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / avgdl))
                score += idf * ((tf * (self.k1 + 1.0)) / max(denom, 1e-9))
            if score > 0.0:
                scores.append((score, cid))

        scores.sort(key=lambda item: item[0], reverse=True)
        return [ChunkMatch(chunk=self.chunks[cid], score=sc) for sc, cid in scores[:limit]]


class BM25Service:
    """Thread-safe, project-scoped BM25Okapi lexical index."""

    def __init__(self):
        self._lock = RLock()
        self._scopes: dict[tuple[str, str], _ScopeIndex] = {}

    def has_scope(self, organization_id: str, project_id: str) -> bool:
        with self._lock:
            return (organization_id, project_id) in self._scopes

    def add_chunks(self, chunks: Sequence[Chunk]) -> None:
        with self._lock:
            for chunk in chunks:
                key = (chunk.organization_id, chunk.project_id)
                idx = self._scopes.setdefault(key, _ScopeIndex())
                idx.add(chunk)

    def remove_document(self, organization_id: str, project_id: str, document_id: str) -> None:
        with self._lock:
            idx = self._scopes.get((organization_id, project_id))
            if idx is not None:
                idx.remove_document(document_id)

    def sync_from_vector_store(self, vectors, organization_id: str, project_id: str) -> int:
        all_chunks: list[Chunk] = []
        offset = None
        while True:
            page, offset = vectors.list_chunks(organization_id, project_id, limit=500, offset=offset)
            all_chunks.extend(page)
            if offset is None:
                break
        with self._lock:
            idx = _ScopeIndex()
            for chunk in all_chunks:
                idx.add(chunk)
            self._scopes[(organization_id, project_id)] = idx
        return len(all_chunks)

    def search(self, organization_id: str, project_id: str, query: str, *,
               document_id: str | None = None, knowledge_types: Sequence[str] | None = None,
               limit: int = 10) -> list[ChunkMatch]:
        with self._lock:
            idx = self._scopes.get((organization_id, project_id))
            if idx is None:
                return []
            return idx.search(query, document_id=document_id, knowledge_types=knowledge_types, limit=limit)

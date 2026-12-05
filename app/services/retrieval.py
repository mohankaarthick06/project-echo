from collections import defaultdict
import json
import time

from sqlalchemy import select

from app.models import Document, DocumentIngestion, DocumentMetadata, IngestionState
from app.schemas import Chunk, RetrievedChunkOut, SearchRequest, SearchResponse
from app.services.bm25 import BM25Service
from app.services.embedding import EmbeddingService


class HybridRetrievalService:
    """Combines dense semantic search, sparse BM25, RRF fusion, metadata filtering, and reference expansion."""

    def __init__(self, sessions, embeddings: EmbeddingService, vectors, bm25: BM25Service,
                 hybrid_alpha: float = 0.65):
        self.sessions = sessions
        self.embeddings = embeddings
        self.vectors = vectors
        self.bm25 = bm25
        self.hybrid_alpha = hybrid_alpha

    def _ensure_bm25(self, organization_id: str, project_id: str) -> None:
        if not self.bm25.has_scope(organization_id, project_id):
            self.bm25.sync_from_vector_store(self.vectors, organization_id, project_id)

    def _load_metadata(self, document_ids: list[str]) -> dict[str, DocumentMetadata]:
        if not document_ids:
            return {}
        with self.sessions() as session:
            rows = session.scalars(
                select(DocumentMetadata).where(DocumentMetadata.document_id.in_(document_ids))
            ).all()
            return {row.document_id: row for row in rows}

    def _find_docs_by_external_ids(self, organization_id: str, project_id: str,
                                    external_ids: list[str]) -> list[str]:
        if not external_ids:
            return []
        with self.sessions() as session:
            rows = session.scalars(
                select(Document.id)
                .join(Document.meta)
                .join(Document.ingestion)
                .where(
                    Document.organization_id == organization_id,
                    Document.project_id == project_id,
                    DocumentMetadata.external_doc_id.in_(external_ids),
                    DocumentIngestion.state == IngestionState.INDEXED,
                )
            ).all()
            return list(rows)

    def search(self, req: SearchRequest) -> SearchResponse:
        t0 = time.perf_counter()
        self._ensure_bm25(req.organization_id, req.project_id)

        candidate_k = max(req.top_k * 4, 25)
        dense_matches = []
        bm25_matches = []

        if req.mode in ("hybrid", "dense"):
            q_vec = self.embeddings.embed([req.query])[0]
            dense_matches = self.vectors.search(
                req.organization_id,
                req.project_id,
                q_vec,
                document_id=req.document_id,
                knowledge_types=req.knowledge_types,
                limit=candidate_k,
            )

        if req.mode in ("hybrid", "bm25"):
            bm25_matches = self.bm25.search(
                req.organization_id,
                req.project_id,
                req.query,
                document_id=req.document_id,
                knowledge_types=req.knowledge_types,
                limit=candidate_k,
            )

        # Fuse rankings via weighted Reciprocal Rank Fusion (RRF)
        rrf_k = 60.0
        chunk_map: dict[str, Chunk] = {}
        dense_scores: dict[str, float] = {}
        bm25_scores: dict[str, float] = {}
        fused_scores: dict[str, float] = defaultdict(float)

        w_dense = self.hybrid_alpha if req.mode == "hybrid" else (1.0 if req.mode == "dense" else 0.0)
        w_bm25 = (1.0 - self.hybrid_alpha) if req.mode == "hybrid" else (1.0 if req.mode == "bm25" else 0.0)

        for rank, match in enumerate(dense_matches, start=1):
            cid = match.chunk.chunk_id
            chunk_map[cid] = match.chunk
            dense_scores[cid] = match.score
            fused_scores[cid] += w_dense * (1.0 / (rrf_k + rank) + 0.15 * max(match.score, 0.0))

        max_bm25 = max((m.score for m in bm25_matches), default=1.0) or 1.0
        for rank, match in enumerate(bm25_matches, start=1):
            cid = match.chunk.chunk_id
            chunk_map[cid] = match.chunk
            bm25_scores[cid] = match.score
            norm_bm25 = match.score / max_bm25
            fused_scores[cid] += w_bm25 * (1.0 / (rrf_k + rank) + 0.15 * norm_bm25)

        ranked_ids = sorted(fused_scores, key=lambda cid: fused_scores[cid], reverse=True)
        doc_ids = list({chunk_map[cid].document_id for cid in ranked_ids})
        meta_map = self._load_metadata(doc_ids)

        source_filter = set(req.source_types) if req.source_types else None
        author_filter = req.author.lower().strip() if req.author else None

        results: list[RetrievedChunkOut] = []
        seen_doc_ids: set[str] = set()
        for cid in ranked_ids:
            chunk = chunk_map[cid]
            meta = meta_map.get(chunk.document_id)
            source_type = meta.source_type if meta else "upload"
            author = meta.author if meta else None
            if source_filter is not None and source_type not in source_filter:
                continue
            if author_filter and (not author or author_filter not in author.lower()):
                continue
            refs = json.loads(meta.references_json) if meta and meta.references_json else []
            results.append(RetrievedChunkOut(
                chunk=chunk,
                score=round(fused_scores[cid], 6),
                dense_score=round(dense_scores.get(cid, 0.0), 4),
                bm25_score=round(bm25_scores.get(cid, 0.0), 4),
                external_doc_id=meta.external_doc_id if meta else None,
                source_type=source_type,
                title=meta.title if meta else chunk.source_name,
                author=author,
                channel_or_thread=meta.channel_or_thread if meta else None,
                timestamp=meta.timestamp if meta else None,
                references=refs,
                via_reference=False,
            ))
            seen_doc_ids.add(chunk.document_id)
            if len(results) >= req.top_k:
                break

        # Reference expansion: surface linked evidence documents referenced by top hits
        if req.expand_references and results and req.document_id is None:
            ref_ext_ids: list[str] = []
            for r in results[:3]:
                for ref in r.references:
                    if ref not in ref_ext_ids:
                        ref_ext_ids.append(ref)
            linked_doc_ids = [
                did for did in self._find_docs_by_external_ids(req.organization_id, req.project_id, ref_ext_ids[:6])
                if did not in seen_doc_ids
            ]
            if linked_doc_ids:
                linked_meta = self._load_metadata(linked_doc_ids)
                for did in linked_doc_ids[:2]:
                    chunks, _ = self.vectors.list_chunks(
                        req.organization_id, req.project_id, document_id=did, limit=1,
                    )
                    if chunks:
                        c = chunks[0]
                        meta = linked_meta.get(did)
                        refs = json.loads(meta.references_json) if meta and meta.references_json else []
                        results.append(RetrievedChunkOut(
                            chunk=c,
                            score=round(results[-1].score * 0.85, 6),
                            dense_score=0.0,
                            bm25_score=0.0,
                            external_doc_id=meta.external_doc_id if meta else None,
                            source_type=meta.source_type if meta else "upload",
                            title=meta.title if meta else c.source_name,
                            author=meta.author if meta else None,
                            channel_or_thread=meta.channel_or_thread if meta else None,
                            timestamp=meta.timestamp if meta else None,
                            references=refs,
                            via_reference=True,
                        ))

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return SearchResponse(
            query=req.query,
            mode=req.mode,
            total_matches=len(results),
            results=results,
            latency_ms=elapsed_ms,
        )

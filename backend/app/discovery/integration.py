"""Adapters for the inspected Member 1 source and Member 2 retrieval contracts.

The integration lead must align both Qdrant collections and add ``indexed=true``
to retrieval at the destination. This adapter checks publication again before
any candidate reaches the reranker or the discovery engine.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from itertools import islice
from typing import Protocol

from sqlalchemy import select, tuple_
from sqlalchemy.orm import aliased, undefer

from .notifications import Notification
from .providers import RetrievalBatch
from .schemas import AccessContext, CurrentIssue, HistoricalCandidate, RecommendationKind, Scope, SourceCitation
from .service import DiscoveryUnavailable


@dataclass(frozen=True)
class SourceKey:
    scope: Scope
    document_id: str
    chunk_id: str

    @classmethod
    def from_citation(cls, citation: SourceCitation) -> "SourceKey":
        return cls(citation.scope, citation.document_id, citation.chunk_id)


@dataclass(frozen=True)
class CanonicalChunk:
    citation: SourceCitation
    content: str


class AuthoritativeSources(Protocol):
    def resolve(self, access: AccessContext, keys: Iterable[SourceKey]) -> Mapping[SourceKey, CanonicalChunk]: ...


class UploadedDocumentSources:
    """Rebuild chunks from Member 1's PostgreSQL bytes using its ingestion components."""

    def __init__(
        self, *, sessions, document_model, ingestion_model, parser, chunker,
        can_read_document: Callable[[AccessContext, Scope, str], bool],
    ):
        self.sessions = sessions
        self.document_model = document_model
        self.ingestion_model = ingestion_model
        self.parser = parser
        self.chunker = chunker
        self.can_read_document = can_read_document

    def resolve(self, access: AccessContext, keys: Iterable[SourceKey]) -> dict[SourceKey, CanonicalChunk]:
        wanted: dict[Scope, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        permissions: dict[tuple[Scope, str], bool] = {}
        try:
            for key in set(keys):
                document_key = key.scope, key.document_id
                if document_key not in permissions:
                    permissions[document_key] = self.can_read_document(access, *document_key) is True
                if permissions[document_key]:
                    wanted[key.scope][key.document_id].add(key.chunk_id)
        except Exception as exc:
            raise DiscoveryUnavailable("Could not verify source permissions.", code="authorization_unavailable") from exc
        if not wanted:
            return {}

        document = self.document_model
        ingestion = self.ingestion_model
        newer = aliased(document)
        newer_published_version = select(newer.id).join(ingestion, newer.id == ingestion.document_id).where(
            newer.organization_id == document.organization_id,
            newer.project_id == document.project_id,
            newer.source_key == document.source_key,
            newer.version > document.version,
            ingestion.state == "indexed",
        ).correlate(document).exists()
        resolved: dict[SourceKey, CanonicalChunk] = {}
        try:
            with self.sessions() as session:
                for scope, chunks_by_document in wanted.items():
                    rows = session.scalars(select(document).join(ingestion, document.id == ingestion.document_id).where(
                        document.organization_id == scope.organization_id,
                        document.project_id == scope.project_id,
                        document.id.in_(chunks_by_document),
                        document.file_type.in_(("pdf", "docx", "pptx")),
                        ingestion.state == "indexed",
                        ~newer_published_version,
                    ).options(undefer(document.source_bytes)))
                    for row in rows:
                        if not row.source_bytes or sha256(row.source_bytes).hexdigest() != row.content_sha256:
                            continue
                        remaining = chunks_by_document[row.id]
                        sections = self.parser.parse(row.file_type, row.source_bytes)
                        for chunk in self.chunker.chunks(row, sections):
                            if chunk.chunk_id not in remaining:
                                continue
                            key = SourceKey(scope, row.id, chunk.chunk_id)
                            if (
                                chunk.document_id == row.id and chunk.organization_id == scope.organization_id
                                and chunk.project_id == scope.project_id and chunk.source_name == row.source_name
                                and chunk.content.strip()
                            ):
                                resolved[key] = CanonicalChunk(SourceCitation(
                                    scope=scope, document_id=row.id, chunk_id=chunk.chunk_id,
                                    source_name=row.source_name, page_number=chunk.page_number,
                                ), chunk.content)
                            remaining.remove(chunk.chunk_id)
                            if not remaining:
                                break
        except Exception as exc:
            raise DiscoveryUnavailable("Could not resolve canonical sources.", code="source_unavailable") from exc
        return resolved


class Member3Memory:
    """Attach scoped, current Member 3 memory only when its text occurs in a verified chunk."""

    _kinds: dict[str, RecommendationKind] = {
        "solution": "documented_solution", "decision": "historical_decision", "lesson_learned": "reusable_lesson",
    }

    def __init__(self, *, sessions, memory_model):
        self.sessions = sessions
        self.memory_model = memory_model

    def for_sources(self, sources: Mapping[SourceKey, CanonicalChunk]) -> dict[SourceKey, tuple[RecommendationKind, str]]:
        if not sources:
            return {}
        model = self.memory_model
        keys = [(k.scope.organization_id, k.scope.project_id, k.document_id, k.chunk_id) for k in sources]
        lookup = tuple_(model.organization_id, model.project_id, model.source_document_id, model.source_chunk_id)
        matches: dict[SourceKey, tuple[RecommendationKind, str]] = {}
        with self.sessions() as session:
            rows = session.scalars(select(model).where(
                lookup.in_(keys), model.is_superseded.is_(False), model.memory_type.in_(tuple(self._kinds)),
            ).order_by(model.version.desc(), model.timestamp.desc(), model.memory_id).limit(100))
            for row in rows:
                key = SourceKey(
                    Scope(organization_id=row.organization_id, project_id=row.project_id),
                    row.source_document_id, row.source_chunk_id,
                )
                text = row.content.strip()
                if text and text in sources[key].content:
                    matches.setdefault(key, (self._kinds[row.memory_type], text))
        return matches


class Member2Retrieval:
    """Invoke Member 2's RRF and reranker only with server-authorized scopes and canonical evidence."""

    def __init__(
        self, *, rag_container, ingestion_collection: str, sources: AuthoritativeSources, memory: Member3Memory | None = None,
    ):
        if not ingestion_collection or rag_container.settings.QDRANT_COLLECTION != ingestion_collection:
            raise DiscoveryUnavailable("Ingestion and retrieval use different collections.", code="retrieval_unavailable")
        self.hybrid = rag_container.hybrid_retriever
        self.reranker = rag_container.reranker
        self.sources = sources
        self.memory = memory

    def retrieve_for_caller(
        self, issue: CurrentIssue, allowed_scopes: frozenset[Scope], access: AccessContext,
    ) -> RetrievalBatch:
        if issue.scope not in allowed_scopes or len(allowed_scopes) > 8:
            raise DiscoveryUnavailable("Invalid discovery retrieval scope budget.", code="retrieval_unavailable")
        hits = {}
        rejected = 0
        try:
            for scope in sorted(allowed_scopes, key=lambda value: (value.organization_id, value.project_id)):
                if scope.organization_id != issue.scope.organization_id:
                    continue
                results = self.hybrid.retrieve(
                    query=issue.text, organization_id=scope.organization_id, project_id=scope.project_id, top_k=8,
                )
                bounded = tuple(islice(results, 9))
                if len(bounded) > 8:
                    raise ValueError("Hybrid retrieval exceeded top_k.")
                for hit in bounded:
                    if (
                        hit.organization_id != scope.organization_id or hit.project_id != scope.project_id
                        or hit.metadata.get("indexed") is not True or not hit.document_id or not hit.chunk_id
                    ):
                        rejected += 1
                        continue
                    hits.setdefault(SourceKey(scope, hit.document_id, hit.chunk_id), hit)
        except Exception as exc:
            raise DiscoveryUnavailable("Hybrid retrieval failed.", code="retrieval_unavailable") from exc

        try:
            sources = self.sources.resolve(access, hits) if hits else {}
        except DiscoveryUnavailable:
            raise
        except Exception as exc:
            raise DiscoveryUnavailable("Could not resolve canonical sources.", code="source_unavailable") from exc
        verified = {}
        for key, hit in hits.items():
            source = sources.get(key)
            if (
                source is not None and SourceKey.from_citation(source.citation) == key
                and source.citation.source_name == hit.source_name and source.citation.page_number == hit.page_number
                and source.content == hit.content
            ):
                verified[key] = (hit, source)
            else:
                rejected += 1

        unavailable = ["graph"]
        memory = {}
        if self.memory is None:
            unavailable.append("memory")
        else:
            try:
                memory = self.memory.for_sources({key: source for key, (_, source) in verified.items()})
            except Exception:
                unavailable.append("memory")

        candidates = []
        try:
            ordered = self.reranker.rerank(issue.text, [hit for hit, _ in verified.values()], top_k=len(verified)) if verified else ()
            seen = set()
            for position, hit in enumerate(islice(ordered, len(verified) + 1), start=1):
                scope = Scope(organization_id=hit.organization_id, project_id=hit.project_id)
                key = SourceKey(scope, hit.document_id, hit.chunk_id)
                if key not in verified or key in seen:
                    raise ValueError("Unexpected reranker identity.")
                seen.add(key)
                _, source = verified[key]
                kind, excerpt = memory.get(key, ("historical_incident", None))
                candidates.append(HistoricalCandidate(
                    scope=scope, historical_issue=source.content, citations=(source.citation,), retrieval_position=position,
                    kind=kind, documented_solution=excerpt if kind == "documented_solution" else None,
                ))
            if len(seen) != len(verified):
                raise ValueError("The reranker omitted verified candidates.")
        except Exception as exc:
            raise DiscoveryUnavailable("Reranking failed.", code="retrieval_unavailable") from exc
        return RetrievalBatch(tuple(candidates), rejected, tuple(unavailable))


def verify_notification_sources(sources: AuthoritativeSources, access: AccessContext, notice: Notification) -> bool:
    keys = [SourceKey.from_citation(citation) for citation in notice.citations]
    resolved = sources.resolve(access, keys)
    if any(key not in resolved or resolved[key].citation != citation for key, citation in zip(keys, notice.citations)):
        return False
    return any(resolved[key].content.strip() == notice.historical_issue for key in keys) and (
        notice.documented_solution is None or any(notice.documented_solution in resolved[key].content for key in keys)
    )

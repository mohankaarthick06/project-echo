"""Discovery dependencies and explicit providers for the standalone fixture run."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from .schemas import AccessContext, CurrentIssue, HistoricalCandidate, Scope


@dataclass(frozen=True)
class RetrievalBatch:
    candidates: tuple[HistoricalCandidate, ...]
    rejected_evidence: int = 0
    unavailable_enrichments: tuple[str, ...] = ()


@runtime_checkable
class CallerScopedRetrieval(Protocol):
    def retrieve_for_caller(
        self, issue: CurrentIssue, allowed_scopes: frozenset[Scope], access: AccessContext,
    ) -> RetrievalBatch: ...


class HistoricalRetrieval(Protocol):
    def retrieve(
        self, issue: CurrentIssue, terms: frozenset[str], allowed_scopes: frozenset[Scope]
    ) -> Sequence[HistoricalCandidate]:
        """Return a bounded batch of scoped evidence and optional normalized scores on [0, 1]."""
        ...


class Authorization(Protocol):
    def allowed_scopes(self, access: AccessContext) -> frozenset[Scope]: ...


class IssueUnderstanding(Protocol):
    def understand(self, issue: CurrentIssue) -> frozenset[str]:
        """Return normalized terms compatible with topic_terms."""
        ...


class RecommendationExplanation(Protocol):
    def explain(self, candidate: HistoricalCandidate, shared_terms: frozenset[str]) -> str: ...


class FixtureRetrieval:
    def __init__(self, candidates: Sequence[HistoricalCandidate]):
        self.candidates = tuple(candidates)

    def retrieve(
        self, issue: CurrentIssue, terms: frozenset[str], allowed_scopes: frozenset[Scope]
    ) -> Sequence[HistoricalCandidate]:
        return tuple(candidate for candidate in self.candidates if candidate.scope in allowed_scopes)


class FixtureAuthorization:
    def __init__(self, grants: Mapping[str, frozenset[Scope]]):
        self.grants = dict(grants)

    def allowed_scopes(self, access: AccessContext) -> frozenset[Scope]:
        return self.grants.get(access.principal_id, frozenset())


STOP_WORDS = frozenset(
    "a an and are as at be been being by can could did do does during for from had has have "
    "how in into is it of on or our should that the their this to was we were what when which "
    "will with would you your".split()
)


def topic_terms(text: str) -> frozenset[str]:
    words = re.findall(r"[^\W_]+(?:[+#]+)?", text.casefold())
    return frozenset(word for word in words if len(word) > 1 and word not in STOP_WORDS)


class KeywordIssueUnderstanding:
    def understand(self, issue: CurrentIssue) -> frozenset[str]:
        return topic_terms(issue.text)


class EvidenceExplanation:
    def explain(self, candidate: HistoricalCandidate, shared_terms: frozenset[str]) -> str:
        topics = ", ".join(sorted(shared_terms)[:5])
        return f"This historical record may be relevant because it shares these topics with the current issue: {topics}."

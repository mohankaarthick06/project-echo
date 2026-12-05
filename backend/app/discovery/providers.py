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


class AdaptionExplanation:
    """Centralized Adaption-backed relevance explanation provider for Discovery."""

    def __init__(self, llm_service=None) -> None:
        self._llm = llm_service

    def explain(self, candidate: HistoricalCandidate, shared_terms: frozenset[str]) -> str:
        from langchain_core.prompts import ChatPromptTemplate

        from app.llm.adaption_client import LLMConfigurationError, LLMServiceError
        from app.llm.service import get_llm_service
        from app.discovery.service import DiscoveryUnavailable

        llm = self._llm or get_llm_service()
        topics = ", ".join(sorted(shared_terms)[:6]) or "general overlap"
        solution_text = candidate.documented_solution or "None documented"
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "Explain concisely in 1-2 sentences why the historical record may help "
                    "with the current issue. State only facts supported by the provided text "
                    "and clearly distinguish possible similarity from a confirmed solution.",
                ),
                (
                    "human",
                    "Shared topics: {topics}\n"
                    "Historical issue: {historical_issue}\n"
                    "Documented solution: {documented_solution}\n"
                    "Source: {source_name}",
                ),
            ]
        )
        source_name = (
            candidate.citations[0].source_name if candidate.citations else "unknown_source"
        )
        try:
            return llm.invoke_prompt(
                prompt,
                {
                    "topics": topics,
                    "historical_issue": candidate.historical_issue,
                    "documented_solution": solution_text,
                    "source_name": source_name,
                },
                temperature=0.1,
            )
        except LLMConfigurationError as exc:
            raise DiscoveryUnavailable(str(exc), code="llm_not_configured") from exc
        except LLMServiceError as exc:
            raise DiscoveryUnavailable(
                "Adaption LLM explanation provider failed.", code="discovery_unavailable"
            ) from exc

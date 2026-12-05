"""Orchestrate scoped retrieval, evidence validation, ranking, and explanation."""

from collections.abc import Callable, Sequence
from typing import Literal, ParamSpec, TypeVar

from pydantic import ValidationError

from .providers import (
    Authorization,
    FixtureAuthorization,
    FixtureRetrieval,
    HistoricalRetrieval,
    IssueUnderstanding,
    RecommendationExplanation,
    topic_terms,
)
from .schemas import (
    AccessContext,
    CurrentIssue,
    DiscoveryResult,
    HistoricalCandidate,
    RankingConfig,
    Recommendation,
    Scope,
    SourceCitation,
)


class DiscoveryAccessDenied(PermissionError):
    """The caller cannot use discovery for the requested scope."""


class DiscoveryUnavailable(RuntimeError):
    """A required discovery dependency is missing or failed."""


P = ParamSpec("P")
T = TypeVar("T")


def _call_provider(provider: str, operation: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    try:
        return operation(*args, **kwargs)
    except Exception as exc:
        raise DiscoveryUnavailable(f"Discovery {provider} provider failed.") from exc


def _citation_key(citation: SourceCitation) -> tuple[Scope, str, str]:
    return citation.scope, citation.document_id, citation.chunk_id


class DiscoveryService:
    def __init__(
        self,
        *,
        mode: Literal["fixture", "real"],
        retrieval: HistoricalRetrieval | None = None,
        authorization: Authorization | None = None,
        understanding: IssueUnderstanding | None = None,
        explanation: RecommendationExplanation | None = None,
        ranking: RankingConfig = RankingConfig(),
    ):
        if mode not in ("fixture", "real"):
            raise ValueError("Discovery mode must be 'fixture' or 'real'.")
        if retrieval is None or authorization is None or understanding is None or explanation is None:
            raise DiscoveryUnavailable(f"Discovery {mode} mode requires all providers to be configured.")
        if mode == "real" and (
            isinstance(retrieval, FixtureRetrieval) or isinstance(authorization, FixtureAuthorization)
        ):
            raise DiscoveryUnavailable("Discovery real mode cannot use fixture retrieval or authorization.")
        self.retrieval = retrieval
        self.authorization = authorization
        self.understanding = understanding
        self.explanation = explanation
        self.ranking = ranking

    def discover(self, issue: CurrentIssue, access: AccessContext) -> DiscoveryResult:
        grants = _call_provider("authorization", self.authorization.allowed_scopes, access)
        if not isinstance(grants, frozenset) or not all(isinstance(scope, Scope) for scope in grants):
            raise DiscoveryUnavailable("Discovery authorization provider returned invalid scopes.")
        if issue.scope not in grants:
            raise DiscoveryAccessDenied("Discovery access denied for the requested scope.")
        allowed_scopes = frozenset(scope for scope in grants if scope.organization_id == issue.scope.organization_id)
        terms = _call_provider("issue understanding", self.understanding.understand, issue)
        if not isinstance(terms, frozenset) or not all(isinstance(term, str) and term.strip() for term in terms):
            raise DiscoveryUnavailable("Discovery issue understanding provider returned invalid terms.")
        if not terms:
            return DiscoveryResult(recommendations=())
        candidates = _call_provider("retrieval", self.retrieval.retrieve, issue, terms, allowed_scopes)
        if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes)):
            raise DiscoveryUnavailable("Discovery retrieval provider returned an invalid candidate list.")

        ranked: list[tuple[float, HistoricalCandidate, frozenset[str]]] = []
        for record in candidates:
            try:
                candidate = HistoricalCandidate.model_validate(record)
            except ValidationError:
                continue
            if candidate.scope not in allowed_scopes or not candidate.citations:
                continue
            if any(citation.scope != candidate.scope for citation in candidate.citations):
                continue

            problem = terms & topic_terms(candidate.historical_issue)
            solution = terms & topic_terms(candidate.documented_solution or "")
            shared_terms = problem | solution
            if not shared_terms or max(len(problem), len(solution)) / len(terms) < self.ranking.min_topic_similarity:
                continue
            score = self._relevance(candidate, len(problem) / len(terms), len(solution) / len(terms))
            if score >= self.ranking.min_relevance:
                ranked.append((score, candidate, shared_terms))

        ranked.sort(key=lambda item: (-item[0], item[1].documented_solution is None, item[1].model_dump_json()))
        return DiscoveryResult(recommendations=self._recommend(ranked))

    def _relevance(self, candidate: HistoricalCandidate, problem: float, solution: float) -> float:
        weights = self.ranking
        signals = (
            (problem, weights.problem_weight),
            (solution if candidate.documented_solution is not None else None, weights.solution_weight),
            (candidate.retrieval_relevance, weights.retrieval_weight),
            (candidate.graph_relevance, weights.graph_weight),
        )
        available = [(score, weight) for score, weight in signals if score is not None and weight > 0]
        return sum(score * weight for score, weight in available) / sum(weight for _, weight in available)

    def _recommend(
        self, ranked: list[tuple[float, HistoricalCandidate, frozenset[str]]]
    ) -> tuple[Recommendation, ...]:
        seen_issues: set[tuple[Scope, str]] = set()
        seen_evidence: set[tuple[Scope, str, str]] = set()
        recommendations = []
        for score, candidate, shared_terms in ranked:
            issue_key = (candidate.scope, " ".join(candidate.historical_issue.casefold().split()))
            citations: dict[tuple[Scope, str, str], SourceCitation] = {}
            for citation in candidate.citations:
                citations.setdefault(_citation_key(citation), citation)
            if issue_key in seen_issues or not (citations.keys() - seen_evidence):
                continue

            explanation = _call_provider("explanation", self.explanation.explain, candidate, shared_terms)
            if not isinstance(explanation, str) or not explanation.strip():
                raise DiscoveryUnavailable("Discovery explanation provider returned no explanation.")
            recommendations.append(Recommendation(
                scope=candidate.scope,
                historical_issue=candidate.historical_issue,
                documented_solution=candidate.documented_solution,
                citations=tuple(citations.values()),
                timestamp=candidate.timestamp,
                relevance_score=score,
                explanation=explanation,
            ))
            seen_issues.add(issue_key)
            seen_evidence.update(citations)
            if len(recommendations) == self.ranking.max_recommendations:
                break
        return tuple(recommendations)

"""Orchestrate scoped retrieval, evidence validation, ranking, and explanation."""

from collections.abc import Callable, Sequence
from itertools import islice
from typing import Literal, ParamSpec, TypeVar

from pydantic import ValidationError

from .providers import (
    Authorization,
    CallerScopedRetrieval,
    FixtureAuthorization,
    FixtureRetrieval,
    HistoricalRetrieval,
    IssueUnderstanding,
    RecommendationExplanation,
    RetrievalBatch,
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

    def __init__(self, message: str, *, code: str = "discovery_unavailable"):
        super().__init__(message)
        self.code = code


P = ParamSpec("P")
T = TypeVar("T")
RankedCandidate = tuple[float, HistoricalCandidate, frozenset[str]]


def _call_provider(provider: str, operation: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    try:
        return operation(*args, **kwargs)
    except DiscoveryUnavailable:
        raise
    except Exception as exc:
        raise DiscoveryUnavailable(f"Discovery {provider} provider failed.") from exc


def _citation_key(citation: SourceCitation) -> tuple[Scope, str, str]:
    return citation.scope, citation.document_id, citation.chunk_id


class DiscoveryService:
    def __init__(
        self,
        *,
        mode: Literal["fixture", "real"],
        retrieval: HistoricalRetrieval | CallerScopedRetrieval | None = None,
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
        self.mode = mode
        self.retrieval = retrieval
        self.authorization = authorization
        self.understanding = understanding
        self.explanation = explanation
        self.ranking = ranking

    def authorized_scopes(self, scope: Scope, access: AccessContext) -> frozenset[Scope]:
        """Resolve fresh grants for the trusted caller and enforce organization isolation."""
        if not isinstance(access, AccessContext):
            raise DiscoveryAccessDenied("Discovery requires trusted caller context.")
        try:
            access = AccessContext.model_validate(access)
        except ValidationError as exc:
            raise DiscoveryAccessDenied("Discovery requires trusted caller context.") from exc
        grants = _call_provider("authorization", self.authorization.allowed_scopes, access)
        if not isinstance(grants, frozenset) or not all(isinstance(scope, Scope) for scope in grants):
            raise DiscoveryUnavailable("Discovery authorization provider returned invalid scopes.")
        try:
            grants = frozenset(Scope.model_validate(grant) for grant in grants)
        except ValidationError as exc:
            raise DiscoveryUnavailable("Discovery authorization provider returned invalid scopes.") from exc
        if scope not in grants:
            raise DiscoveryAccessDenied("Discovery access denied for the requested scope.")
        return frozenset(grant for grant in grants if grant.organization_id == scope.organization_id)

    def discover(self, issue: CurrentIssue, access: AccessContext) -> DiscoveryResult:
        allowed_scopes = self.authorized_scopes(issue.scope, access)
        terms = _call_provider("issue understanding", self.understanding.understand, issue)
        if not isinstance(terms, frozenset) or not all(isinstance(term, str) and term.strip() for term in terms):
            raise DiscoveryUnavailable("Discovery issue understanding provider returned invalid terms.")
        if not terms:
            return DiscoveryResult(recommendations=())
        rejected_evidence = 0
        unavailable_enrichments = ()
        if isinstance(self.retrieval, CallerScopedRetrieval):
            response = _call_provider("retrieval", self.retrieval.retrieve_for_caller, issue, allowed_scopes, access)
            if not isinstance(response, RetrievalBatch):
                raise DiscoveryUnavailable("Discovery retrieval provider returned an invalid adapter batch.")
            candidates = response.candidates
            rejected_evidence = response.rejected_evidence
            unavailable_enrichments = response.unavailable_enrichments
        else:
            candidates = _call_provider("retrieval", self.retrieval.retrieve, issue, terms, allowed_scopes)
        if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes)):
            raise DiscoveryUnavailable("Discovery retrieval provider returned an invalid candidate list.")
        if self.mode == "real" and not isinstance(self.retrieval, CallerScopedRetrieval):
            raise DiscoveryUnavailable("Real retrieval requires canonical source verification.", code="source_unavailable")
        batch = _call_provider("retrieval", lambda: tuple(islice(candidates, self.ranking.max_candidates + 1)))
        if len(batch) > self.ranking.max_candidates:
            raise DiscoveryUnavailable("Discovery retrieval provider exceeded the candidate limit.")

        ranked: list[RankedCandidate] = []
        for candidate in self._eligible_candidates(batch, allowed_scopes):
            problem = terms & topic_terms(candidate.historical_issue)
            solution = terms & topic_terms(candidate.documented_solution or "")
            shared_terms = problem | solution
            if not shared_terms or max(len(problem), len(solution)) / len(terms) < self.ranking.min_topic_similarity:
                continue
            score = self._relevance(candidate, len(problem) / len(terms), len(solution) / len(terms))
            if score >= self.ranking.min_relevance:
                ranked.append((score, candidate, shared_terms))

        ranked.sort(key=lambda item: (
            -item[0], item[1].documented_solution is None,
            item[1].retrieval_position or float("inf"), item[1].model_dump_json(),
        ))
        unique = self._deduplicate(ranked)
        return DiscoveryResult(
            recommendations=tuple(self._recommend(*item) for item in unique[:self.ranking.max_recommendations]),
            rejected_evidence=rejected_evidence,
            unavailable_enrichments=unavailable_enrichments,
        )

    def _eligible_candidates(
        self, candidates: Sequence[HistoricalCandidate], allowed_scopes: frozenset[Scope]
    ) -> list[HistoricalCandidate]:
        eligible = []
        metadata: dict[tuple[Scope, str, str], SourceCitation] = {}
        conflicts = set()
        for record in candidates:
            try:
                candidate = HistoricalCandidate.model_validate(record)
            except ValidationError:
                continue
            if candidate.scope not in allowed_scopes or not candidate.citations:
                continue
            if any(citation.scope != candidate.scope for citation in candidate.citations):
                continue
            eligible.append(candidate)
            for citation in candidate.citations:
                key = _citation_key(citation)
                if metadata.setdefault(key, citation) != citation:
                    conflicts.add(key)
        return [record for record in eligible if all(_citation_key(c) not in conflicts for c in record.citations)]

    def _relevance(self, candidate: HistoricalCandidate, problem: float, solution: float) -> float:
        weights = self.ranking
        signals = (
            (problem, weights.problem_weight),
            (solution if candidate.documented_solution is not None else None, weights.solution_weight),
            (candidate.retrieval_relevance, weights.retrieval_weight),
            (candidate.graph_relevance, weights.graph_weight),
        )
        available = [(score, weight) for score, weight in signals if score is not None and weight > 0]
        scale = max(weight for _, weight in available)
        scaled = [(score, weight / scale) for score, weight in available]
        return sum(score * weight for score, weight in scaled) / sum(weight for _, weight in scaled)

    @staticmethod
    def _deduplicate(ranked: list[RankedCandidate]) -> list[RankedCandidate]:
        seen_issues: set[tuple[Scope, str]] = set()
        seen_evidence: set[tuple[Scope, str, str]] = set()
        selected = []
        # Prefer a qualifying record with a documented solution when evidence is repeated.
        for index in sorted(range(len(ranked)), key=lambda i: ranked[i][1].documented_solution is None):
            _, candidate, _ = ranked[index]
            issue_key = (candidate.scope, " ".join(candidate.historical_issue.casefold().split()))
            evidence = {_citation_key(citation) for citation in candidate.citations}
            if issue_key in seen_issues or not (evidence - seen_evidence):
                continue
            seen_issues.add(issue_key)
            seen_evidence.update(evidence)
            selected.append(index)
        return [ranked[index] for index in sorted(selected)]

    def _recommend(self, score: float, candidate: HistoricalCandidate, shared_terms: frozenset[str]) -> Recommendation:
        explanation = _call_provider("explanation", self.explanation.explain, candidate, shared_terms)
        if not isinstance(explanation, str) or not explanation.strip():
            raise DiscoveryUnavailable("Discovery explanation provider returned no explanation.")
        return Recommendation(
            scope=candidate.scope,
            historical_issue=candidate.historical_issue,
            documented_solution=candidate.documented_solution,
            citations=tuple(dict.fromkeys(candidate.citations)),
            timestamp=candidate.timestamp,
            relevance_score=score,
            explanation=explanation,
            kind="documented_solution" if candidate.documented_solution is not None else candidate.kind,
        )

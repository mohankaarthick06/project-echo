"""Internal discovery models pending the shared API contract."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


ScopeId = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
NonBlankText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SourceIdentifier = Annotated[str, StringConstraints(pattern=r"\S")]
NormalizedScore = Annotated[float, Field(ge=0, le=1, strict=True, allow_inf_nan=False)]
PageNumber = Annotated[int, Field(ge=1, strict=True)]
RecommendationKind = Literal["historical_incident", "documented_solution", "historical_decision", "reusable_lesson"]


class Scope(BaseModel):
    model_config = ConfigDict(frozen=True, revalidate_instances="always")

    organization_id: ScopeId
    project_id: ScopeId


class AccessContext(BaseModel):
    """Caller identity established by a trusted entry point, separate from issue input."""

    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    principal_id: SourceIdentifier


class CurrentIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: Scope
    text: NonBlankText


class SourceCitation(BaseModel):
    model_config = ConfigDict(frozen=True, revalidate_instances="always")

    scope: Scope
    document_id: SourceIdentifier
    chunk_id: SourceIdentifier
    source_name: SourceIdentifier
    page_number: PageNumber | None = None


class HistoricalCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, revalidate_instances="always")

    scope: Scope
    historical_issue: SourceIdentifier
    documented_solution: SourceIdentifier | None = None
    citations: tuple[SourceCitation, ...] = ()
    timestamp: datetime | None = None
    retrieval_relevance: NormalizedScore | None = None
    graph_relevance: NormalizedScore | None = None
    retrieval_position: int | None = Field(default=None, ge=1, strict=True)
    kind: RecommendationKind = "historical_incident"


class Recommendation(BaseModel):
    scope: Scope
    historical_issue: str
    documented_solution: str | None
    citations: tuple[SourceCitation, ...]
    timestamp: datetime | None
    relevance_score: NormalizedScore
    explanation: NonBlankText
    kind: RecommendationKind = "historical_incident"


class DiscoveryResult(BaseModel):
    recommendations: tuple[Recommendation, ...]
    rejected_evidence: int = 0
    unavailable_enrichments: tuple[str, ...] = ()


class RankingConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    problem_weight: float = Field(default=0.65, gt=0, allow_inf_nan=False)
    solution_weight: float = Field(default=0.15, ge=0, allow_inf_nan=False)
    retrieval_weight: float = Field(default=0.25, ge=0, allow_inf_nan=False)
    graph_weight: float = Field(default=0.10, ge=0, allow_inf_nan=False)
    min_topic_similarity: NormalizedScore = 0.60
    min_relevance: NormalizedScore = 0.35
    max_recommendations: int = Field(default=5, ge=1)
    max_candidates: int = Field(default=100, ge=1)

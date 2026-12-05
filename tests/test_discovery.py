from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import permutations
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.discovery.providers import (
    EvidenceExplanation,
    FixtureAuthorization,
    FixtureRetrieval,
    KeywordIssueUnderstanding,
)
from app.discovery.schemas import (
    AccessContext,
    CurrentIssue,
    HistoricalCandidate,
    RankingConfig,
    Scope,
    SourceCitation,
)
from app.discovery.service import DiscoveryAccessDenied, DiscoveryService, DiscoveryUnavailable


ORION = Scope(organization_id="echo_labs", project_id="orion")
ATLAS = Scope(organization_id="echo_labs", project_id="atlas")
RESTRICTED = Scope(organization_id="echo_labs", project_id="restricted")
ACCESS = AccessContext(principal_id="engineer")
ISSUE = CurrentIssue(
    scope=ORION,
    text="PostgreSQL schema migration locks block checkout during deployment.",
)
ATLAS_SOURCE = SourceCitation(
    scope=ATLAS,
    document_id="atlas-postmortem-17",
    chunk_id="atlas-postmortem-17-chunk-3",
    source_name="atlas-migration-postmortem.pdf",
    page_number=5,
)
ATLAS_RECORD = HistoricalCandidate(
    scope=ATLAS,
    historical_issue="PostgreSQL schema migration locks blocked checkout during deployment.",
    documented_solution="Split the migration into short batches and set a lock timeout.",
    citations=(ATLAS_SOURCE,),
    retrieval_relevance=0.84,
)


class RecordingRetrieval(FixtureRetrieval):
    def __init__(self, candidates):
        super().__init__(candidates)
        self.requested_scopes = []

    def retrieve(self, issue, terms, allowed_scopes):
        self.requested_scopes.append(allowed_scopes)
        # Deliberately simulate an upstream provider that ignores scope filters.
        return self.candidates


class RecordingExplanation(EvidenceExplanation):
    def __init__(self):
        self.candidates = []

    def explain(self, candidate, shared_terms):
        self.candidates.append(candidate)
        return super().explain(candidate, shared_terms)


def test_discover_atlas_solution_with_exact_evidence():
    irrelevant = HistoricalCandidate(
        scope=ATLAS,
        historical_issue="The accounting dashboard showed stale exchange rates.",
        citations=(SourceCitation(
            scope=ATLAS,
            document_id="billing-report",
            chunk_id="billing-report-chunk-1",
            source_name="billing-report.pdf",
            page_number=1,
        ),),
        retrieval_relevance=0.25,
    )
    restricted = HistoricalCandidate(
        scope=RESTRICTED,
        historical_issue=ISSUE.text,
        documented_solution="Restricted project notes.",
        citations=(SourceCitation(
            scope=RESTRICTED,
            document_id="restricted-postmortem",
            chunk_id="restricted-chunk-1",
            source_name="restricted.pdf",
            page_number=2,
        ),),
        retrieval_relevance=1.0,
    )
    retrieval = RecordingRetrieval((irrelevant, restricted, ATLAS_RECORD, ATLAS_RECORD))
    explanation = RecordingExplanation()
    service = DiscoveryService(
        mode="fixture",
        retrieval=retrieval,
        authorization=FixtureAuthorization({ACCESS.principal_id: frozenset({ORION, ATLAS})}),
        understanding=KeywordIssueUnderstanding(),
        explanation=explanation,
    )

    result = service.discover(ISSUE, ACCESS)
    retrieval.candidates = tuple(reversed(retrieval.candidates))
    repeated = service.discover(ISSUE, ACCESS)

    assert result == repeated
    assert len(result.recommendations) == 1
    recommendation = result.recommendations[0]
    assert recommendation.scope == ATLAS
    assert recommendation.historical_issue == ATLAS_RECORD.historical_issue
    assert recommendation.documented_solution == ATLAS_RECORD.documented_solution
    assert recommendation.citations == (ATLAS_SOURCE,)
    assert "may be relevant" in recommendation.explanation
    assert retrieval.requested_scopes == [frozenset({ORION, ATLAS})] * 2
    assert explanation.candidates == [ATLAS_RECORD, ATLAS_RECORD]


def fixture_service(candidates=(), **providers):
    options = {
        "mode": "fixture",
        "retrieval": FixtureRetrieval(candidates),
        "authorization": FixtureAuthorization({ACCESS.principal_id: frozenset({ORION, ATLAS})}),
        "understanding": KeywordIssueUnderstanding(),
        "explanation": EvidenceExplanation(),
    }
    return DiscoveryService(**(options | providers))


@pytest.mark.parametrize("text", ["", " \n\t "])
def test_empty_issue_is_rejected(text):
    with pytest.raises(ValidationError):
        CurrentIssue(scope=ORION, text=text)


def test_no_relevant_matches_skips_explanation_even_with_high_retrieval_score():
    unrelated = ATLAS_RECORD.model_copy(update={
        "historical_issue": "The accounting dashboard showed stale exchange rates.",
        "documented_solution": None,
        "retrieval_relevance": 1.0,
    })
    explanation = RecordingExplanation()
    service = fixture_service((unrelated,), explanation=explanation)

    assert service.discover(ISSUE, ACCESS).recommendations == ()
    assert explanation.candidates == []


def test_weak_topic_match_is_excluded_until_the_thresholds_are_changed():
    weak = ATLAS_RECORD.model_copy(update={
        "historical_issue": "The accounting dashboard reported slow PostgreSQL queries.",
        "documented_solution": None,
        "retrieval_relevance": None,
    })
    relaxed = RankingConfig(min_topic_similarity=0.1, min_relevance=0.1)

    assert fixture_service((weak,)).discover(ISSUE, ACCESS).recommendations == ()
    assert len(fixture_service((weak,), ranking=relaxed).discover(ISSUE, ACCESS).recommendations) == 1


def test_missing_solution_page_timestamp_and_optional_scores_are_preserved():
    unpaginated = ATLAS_SOURCE.model_copy(update={"page_number": None})
    record = ATLAS_RECORD.model_copy(update={
        "historical_issue": ISSUE.text,
        "documented_solution": None,
        "citations": (unpaginated,),
        "retrieval_relevance": None,
    })

    (recommendation,) = fixture_service((record,)).discover(ISSUE, ACCESS).recommendations

    assert recommendation.documented_solution is None
    assert recommendation.citations == (unpaginated,)
    assert recommendation.citations[0].page_number is None
    assert recommendation.timestamp is None
    assert recommendation.relevance_score == pytest.approx(1.0)


@pytest.mark.parametrize("field", ["document_id", "chunk_id", "source_name"])
def test_missing_source_identifiers_do_not_reach_the_explainer(field):
    incomplete = ATLAS_SOURCE.model_dump()
    del incomplete[field]
    invalid = SourceCitation.model_construct(**incomplete)
    record = ATLAS_RECORD.model_copy(update={"citations": (invalid,)})
    ungrounded = ATLAS_RECORD.model_copy(update={"citations": ()})
    explanation = RecordingExplanation()
    service = fixture_service((record, ungrounded), explanation=explanation)

    assert service.discover(ISSUE, ACCESS).recommendations == ()
    assert explanation.candidates == []


def test_duplicate_evidence_is_removed_from_citations_and_recommendations():
    record = ATLAS_RECORD.model_copy(update={"citations": (ATLAS_SOURCE, ATLAS_SOURCE)})
    repeated = ATLAS_RECORD.model_copy(update={"historical_issue": ATLAS_RECORD.historical_issue + " It recurred."})
    explanation = RecordingExplanation()

    result = fixture_service((record, repeated), explanation=explanation).discover(ISSUE, ACCESS)

    assert len(result.recommendations) == 1
    assert result.recommendations[0].citations == (ATLAS_SOURCE,)
    assert len(explanation.candidates) == 1


def test_tied_ranking_is_bounded_stable_and_keeps_an_old_record_eligible():
    older = ATLAS_RECORD.model_copy(update={"timestamp": datetime(2001, 1, 1, tzinfo=UTC)})
    newer = ATLAS_RECORD.model_copy(update={
        "timestamp": datetime(2025, 1, 1, tzinfo=UTC),
        "historical_issue": "A PostgreSQL schema migration blocked checkout locks during deployment.",
        "citations": (ATLAS_SOURCE.model_copy(update={"document_id": "atlas-2", "chunk_id": "chunk-2"}),),
    })
    full = fixture_service((older, newer)).discover(ISSUE, ACCESS)
    swapped = fixture_service((newer, older)).discover(ISSUE, ACCESS)
    bounded = fixture_service((older, newer), ranking=RankingConfig(max_recommendations=1)).discover(ISSUE, ACCESS)

    assert full == swapped
    assert len(full.recommendations) == 2
    assert full.recommendations[0].relevance_score == full.recommendations[1].relevance_score
    assert {result.timestamp for result in full.recommendations} == {older.timestamp, newer.timestamp}
    assert bounded.recommendations == full.recommendations[:1]


def test_ungranted_issue_scope_is_denied_before_retrieval():
    retrieval = RecordingRetrieval((ATLAS_RECORD,))
    service = fixture_service(retrieval=retrieval)

    with pytest.raises(DiscoveryAccessDenied):
        service.discover(CurrentIssue(scope=RESTRICTED, text=ISSUE.text), ACCESS)

    assert retrieval.requested_scopes == []


def test_cross_organization_and_mixed_scope_evidence_are_rejected():
    other_atlas = Scope(organization_id="other_company", project_id=ATLAS.project_id)
    other_source = ATLAS_SOURCE.model_copy(update={"scope": other_atlas})
    outside = ATLAS_RECORD.model_copy(update={"scope": other_atlas, "citations": (other_source,)})
    mixed = ATLAS_RECORD.model_copy(update={"citations": (ATLAS_SOURCE, other_source)})
    retrieval = RecordingRetrieval((outside, mixed, ATLAS_RECORD))
    explanation = RecordingExplanation()
    authorization = FixtureAuthorization({ACCESS.principal_id: frozenset({ORION, ATLAS, other_atlas})})
    service = fixture_service(retrieval=retrieval, authorization=authorization, explanation=explanation)

    (recommendation,) = service.discover(ISSUE, ACCESS).recommendations

    assert recommendation.citations == (ATLAS_SOURCE,)
    assert retrieval.requested_scopes == [frozenset({ORION, ATLAS})]
    assert explanation.candidates == [ATLAS_RECORD]


def test_retrieval_failure_is_explicit():
    class FailedRetrieval:
        def retrieve(self, issue, terms, allowed_scopes):
            raise TimeoutError("internal upstream details")

    explanation = RecordingExplanation()
    service = fixture_service(retrieval=FailedRetrieval(), explanation=explanation)

    with pytest.raises(DiscoveryUnavailable, match=r"^Discovery retrieval provider failed\.$") as exc:
        service.discover(ISSUE, ACCESS)

    assert isinstance(exc.value.__cause__, TimeoutError)
    assert explanation.candidates == []


def test_invalid_explanation_is_an_explicit_failure():
    class EmptyExplanation:
        def explain(self, candidate, shared_terms):
            return " "

    service = fixture_service((ATLAS_RECORD,), explanation=EmptyExplanation())

    with pytest.raises(DiscoveryUnavailable, match="returned no explanation"):
        service.discover(ISSUE, ACCESS)


def test_real_mode_requires_configured_providers_and_rejects_fixtures():
    with pytest.raises(DiscoveryUnavailable, match="real mode requires all providers"):
        DiscoveryService(mode="real")

    with pytest.raises(DiscoveryUnavailable, match="real mode cannot use fixture"):
        fixture_service((ATLAS_RECORD,), mode="real")


def test_unavailable_real_retrieval_cannot_be_reported_as_no_matches():
    retrieval = Mock()
    retrieval.retrieve.return_value = None
    authorization = Mock()
    authorization.allowed_scopes.return_value = frozenset({ORION, ATLAS})
    explanation = RecordingExplanation()
    service = DiscoveryService(
        mode="real",
        retrieval=retrieval,
        authorization=authorization,
        understanding=KeywordIssueUnderstanding(),
        explanation=explanation,
    )

    with pytest.raises(DiscoveryUnavailable, match="invalid candidate list"):
        service.discover(ISSUE, ACCESS)

    assert explanation.candidates == []


@pytest.mark.parametrize("response", [{"results": []}, "[]", b"[]", 12])
def test_invalid_retrieval_envelopes_fail_explicitly(response):
    retrieval = Mock()
    retrieval.retrieve.return_value = response
    with pytest.raises(DiscoveryUnavailable, match="invalid candidate list"):
        fixture_service(retrieval=retrieval).discover(ISSUE, ACCESS)


@pytest.mark.parametrize("field,score", [
    ("retrieval_relevance", True), ("retrieval_relevance", "0.9"), ("retrieval_relevance", float("nan")),
    ("graph_relevance", float("inf")), ("graph_relevance", -0.1), ("graph_relevance", 1.1),
])
def test_invalid_scores_cannot_reach_explanation(field, score):
    invalid = ATLAS_RECORD.model_copy(update={field: score})
    explanation = RecordingExplanation()
    result = fixture_service((invalid, ATLAS_RECORD), explanation=explanation).discover(ISSUE, ACCESS)
    assert len(result.recommendations) == 1
    assert explanation.candidates == [ATLAS_RECORD]


def test_large_finite_ranking_weights_keep_scores_finite():
    complete = ATLAS_RECORD.model_copy(update={"historical_issue": ISSUE.text, "documented_solution": None})
    ranking = RankingConfig(problem_weight=1e308, retrieval_weight=1e308)
    (result,) = fixture_service((complete,), ranking=ranking).discover(ISSUE, ACCESS).recommendations
    assert result.relevance_score == pytest.approx(0.92)


def test_conflicting_citation_metadata_is_withheld_even_when_candidates_are_reordered():
    conflicting = ATLAS_RECORD.model_copy(update={"citations": (ATLAS_SOURCE.model_copy(update={"page_number": None}),)})
    alternate = ATLAS_RECORD.model_copy(update={"citations": (ATLAS_SOURCE.model_copy(update={"chunk_id": "verified"}),)})
    for order in permutations((ATLAS_RECORD, conflicting, alternate)):
        explanation = RecordingExplanation()
        (result,) = fixture_service(order, explanation=explanation).discover(ISSUE, ACCESS).recommendations
        assert result.citations == alternate.citations
        assert explanation.candidates == [alternate]


def test_citation_from_ungranted_project_cannot_hide_in_an_authorized_candidate():
    restricted = ATLAS_SOURCE.model_copy(update={"scope": RESTRICTED})
    attack = ATLAS_RECORD.model_copy(update={"citations": (ATLAS_SOURCE, restricted)})
    explanation = RecordingExplanation()
    result = fixture_service((attack,), explanation=explanation).discover(ISSUE, ACCESS)
    assert result.recommendations == ()
    assert explanation.candidates == []


def test_identity_cannot_be_supplied_by_issue_input_or_requested_scope():
    with pytest.raises(ValidationError):
        CurrentIssue.model_validate({**ISSUE.model_dump(), "principal_id": ACCESS.principal_id})

    retrieval = RecordingRetrieval((ATLAS_RECORD,))
    with pytest.raises(DiscoveryAccessDenied):
        fixture_service(retrieval=retrieval).discover(ISSUE, AccessContext(principal_id="unknown"))
    assert retrieval.requested_scopes == []


def test_malformed_grants_fail_closed_even_when_the_requested_scope_is_present():
    authorization = Mock()
    malformed = Scope.model_construct(organization_id="echo_labs", project_id="")
    authorization.allowed_scopes.return_value = frozenset({ORION, ATLAS, malformed})
    retrieval = RecordingRetrieval((ATLAS_RECORD,))
    with pytest.raises(DiscoveryUnavailable, match="invalid scopes"):
        fixture_service(retrieval=retrieval, authorization=authorization).discover(ISSUE, ACCESS)
    assert retrieval.requested_scopes == []


def test_oversized_candidate_batch_reads_only_limit_plus_one():
    class OversizedBatch(Sequence):
        def __init__(self):
            self.reads = []

        def __len__(self):
            return 10_000

        def __getitem__(self, index):
            self.reads.append(index)
            return ATLAS_RECORD

    batch = OversizedBatch()
    retrieval = Mock()
    retrieval.retrieve.return_value = batch
    explanation = RecordingExplanation()
    service = fixture_service(retrieval=retrieval, explanation=explanation, ranking=RankingConfig(max_candidates=2))
    with pytest.raises(DiscoveryUnavailable, match="exceeded the candidate limit"):
        service.discover(ISSUE, ACCESS)
    assert batch.reads == [0, 1, 2]
    assert explanation.candidates == []


def test_exact_candidate_limit_is_accepted_and_ranking_is_order_independent():
    records = tuple(
        ATLAS_RECORD.model_copy(update={
            "historical_issue": f"{ISSUE.text} Incident {index}.",
            "citations": (ATLAS_SOURCE.model_copy(update={"chunk_id": f"incident-{index}"}),),
        })
        for index in range(3)
    )
    config = RankingConfig(max_candidates=3, max_recommendations=2)
    baseline = fixture_service(records, ranking=config).discover(ISSUE, ACCESS)
    assert len(baseline.recommendations) == 2
    for order in permutations(records):
        assert fixture_service(order, ranking=config).discover(ISSUE, ACCESS) == baseline


def test_lazy_candidate_read_failure_is_reported_as_retrieval_failure():
    class BrokenBatch(Sequence):
        def __len__(self):
            return 1

        def __getitem__(self, index):
            raise TimeoutError("stream stopped")

    retrieval = Mock()
    retrieval.retrieve.return_value = BrokenBatch()
    with pytest.raises(DiscoveryUnavailable, match="retrieval provider failed"):
        fixture_service(retrieval=retrieval).discover(ISSUE, ACCESS)


@pytest.mark.parametrize("provider,method", [
    ("authorization", "allowed_scopes"), ("understanding", "understand"), ("explanation", "explain"),
])
def test_provider_exception_is_reported_without_returning_a_recommendation(provider, method):
    unavailable = Mock()
    getattr(unavailable, method).side_effect = TimeoutError("internal details")
    with pytest.raises(DiscoveryUnavailable, match=r"provider failed\.$") as exc:
        fixture_service((ATLAS_RECORD,), **{provider: unavailable}).discover(ISSUE, ACCESS)
    assert isinstance(exc.value.__cause__, TimeoutError)


def test_duplicate_does_not_discard_the_documented_solution():
    summary_only = ATLAS_RECORD.model_copy(update={"documented_solution": None, "retrieval_relevance": 1.0})
    for order in permutations((summary_only, ATLAS_RECORD)):
        (record,) = fixture_service(order).discover(ISSUE, ACCESS).recommendations
        assert record.documented_solution == ATLAS_RECORD.documented_solution


def test_high_retrieval_score_does_not_rescue_a_different_incident_with_shared_terms():
    ambiguous = ATLAS_RECORD.model_copy(update={
        "historical_issue": "PostgreSQL checkout deployment triggered a CDN configuration warning.",
        "documented_solution": None,
        "retrieval_relevance": 1.0,
    })
    assert fixture_service((ambiguous,)).discover(ISSUE, ACCESS).recommendations == ()

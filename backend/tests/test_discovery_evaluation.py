import pytest

from app.discovery.evaluation import ATLAS, _candidate, _score_case, run_evaluation
from app.discovery.evaluation_cases import CASES, Case, Record
from app.discovery.schemas import DiscoveryResult, Recommendation


def test_eval_runs_labeled_cases_through_service_and_measures_latency():
    report = run_evaluation(repeats=2)

    assert len({case.id for case in CASES}) == report["cases"] == 18
    assert report["answerable_cases"] == 12
    assert report["no_match_cases"] == 6
    assert report["fixture_latency_ms"]["samples"] == 36
    assert report["fixture_latency_ms"]["p95"] > 0
    for metric in ("precision_at_3", "recall_at_3", "mean_reciprocal_rank", "correct_no_match_rate"):
        assert 0 <= report[metric] <= 1


def test_eval_counts_late_hits_duplicate_evidence_and_wrong_citation_metadata():
    good = Record("good", "Historical warehouse export failed checksum validation", 0.8, 3)
    other = Record("other", "Warehouse export hit a disk quota", 0.5)
    private = Record("private", "Restricted warehouse details", 0.9, 1, project="restricted")
    case = Case("audit", "Warehouse export failed checksum validation", (good.id,), (good, other, private))

    def recommendation(record, **citation_fields):
        item = _candidate(record)
        return Recommendation(
            scope=ATLAS,
            historical_issue=item.historical_issue,
            documented_solution=None,
            citations=(item.citations[0].model_copy(update=citation_fields),),
            timestamp=None,
            relevance_score=0.5,
            explanation="Synthetic audit evidence.",
        )

    untrusted = recommendation(private, scope=ATLAS)
    result = DiscoveryResult(recommendations=(
        recommendation(other), recommendation(good, page_number=4), recommendation(good), untrusted,
    ))
    metrics = _score_case(case, result, [_candidate(private).model_copy(update={"citations": untrusted.citations})])

    assert metrics["hits_at_3"] == metrics["relevant_documents_at_3"] == 1
    assert metrics["reciprocal_rank"] == 0.5
    assert metrics["citations_exact"] == 2
    assert metrics["duplicate_recommendations"] == 1
    assert metrics["unauthorized_response_citations"] == metrics["unauthorized_explanation_citations"] == 1
    assert metrics["unauthorized_response_scopes"] == 0
    assert metrics["unauthorized_explanation_scopes"] == 1


def test_eval_rejects_labels_for_forbidden_evidence():
    private = Record("private", "Restricted warehouse data", 0.9, project="restricted")
    case = Case("forbidden", "Warehouse issue", (private.id,), (private,))
    with pytest.raises(ValueError, match="unauthorized evidence"):
        run_evaluation((case,), repeats=1)

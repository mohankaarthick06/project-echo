"""Run with python -m app.discovery.evaluation [--repeats N] [--holdout | --independent]."""

import argparse
import json
from math import ceil
from statistics import mean, median
from time import perf_counter_ns

from .evaluation_cases import CASES, Case, Record
from .holdout_cases import CASES as HOLDOUT_CASES
from .independent_cases import CASES as INDEPENDENT_CASES
from .providers import EvidenceExplanation, FixtureAuthorization, FixtureRetrieval, KeywordIssueUnderstanding
from .schemas import AccessContext, CurrentIssue, DiscoveryResult, HistoricalCandidate, Scope, SourceCitation
from .service import DiscoveryService


K = 3
ORION = Scope(organization_id="echo_eval", project_id="orion")
ATLAS = Scope(organization_id="echo_eval", project_id="atlas")
FOREIGN_ATLAS = Scope(organization_id="other_eval", project_id="atlas")
ACCESS = AccessContext(principal_id="eval-engineer")
EXPECTED_SCOPES = frozenset({ORION, ATLAS})


class UnfilteredRetrieval(FixtureRetrieval):
    """Exercise service-side authorization even if retrieval ignores its scope filter."""

    requested_scopes: frozenset[Scope] = frozenset()

    def retrieve(self, issue, terms, allowed_scopes):
        self.requested_scopes = allowed_scopes
        return self.candidates


class AuditedExplanation(EvidenceExplanation):
    def __init__(self):
        self.candidates: list[HistoricalCandidate] = []

    def explain(self, candidate, shared_terms):
        self.candidates.append(candidate)
        return super().explain(candidate, shared_terms)


def _candidate(record: Record) -> HistoricalCandidate:
    scope = Scope(organization_id=record.organization, project_id=record.project)
    return HistoricalCandidate(
        scope=scope,
        historical_issue=record.issue,
        documented_solution=record.solution,
        retrieval_relevance=record.score,
        citations=(SourceCitation(
            scope=scope,
            document_id=record.id,
            chunk_id=f"chunk-{record.id}",
            source_name=f"{record.id}.pdf" if record.page is not None else f"{record.id}.docx",
            page_number=record.page,
        ),),
    )


def _source_matches(citation: SourceCitation, record: Record | None) -> bool:
    if record is None:
        return False
    return (
        citation.scope.organization_id, citation.scope.project_id,
        citation.document_id, citation.chunk_id, citation.source_name, citation.page_number,
    ) == (
        record.organization, record.project, record.id, f"chunk-{record.id}",
        f"{record.id}.{'pdf' if record.page is not None else 'docx'}", record.page,
    )


def _score_case(case: Case, result: DiscoveryResult, explained: list[HistoricalCandidate]) -> dict:
    catalog = {record.id: record for record in case.candidates}
    if not set(case.relevant) <= catalog.keys():
        raise ValueError(f"Case {case.id} labels evidence missing from its catalog.")
    forbidden = {
        record.id for record in case.candidates
        if (record.organization, record.project) not in {("echo_eval", "orion"), ("echo_eval", "atlas")}
    }
    if forbidden.intersection(case.relevant):
        raise ValueError(f"Case {case.id} labels unauthorized evidence as relevant.")
    forbidden_chunks = {f"chunk-{document}" for document in forbidden}
    relevant_remaining = set(case.relevant)
    seen_documents = set()
    seen_issues = set()
    returned = []
    hits = 0
    relevant_documents_at_3 = 0
    duplicates = 0
    reciprocal_rank = 0.0
    for rank, recommendation in enumerate(result.recommendations, start=1):
        documents = {citation.document_id for citation in recommendation.citations}
        issue = (recommendation.scope, " ".join(recommendation.historical_issue.casefold().split()))
        if issue in seen_issues or documents & seen_documents:
            duplicates += 1
        seen_documents.update(documents)
        seen_issues.add(issue)
        returned.extend(recommendation.citations)
        new_hits = documents & relevant_remaining
        if new_hits:
            if not reciprocal_rank:
                reciprocal_rank = 1 / rank
            if rank <= K:
                hits += 1
                relevant_documents_at_3 += len(new_hits)
            relevant_remaining.difference_update(new_hits)

    def leaks(citations: list[SourceCitation]) -> int:
        return sum(
            citation.scope not in EXPECTED_SCOPES
            or citation.document_id in forbidden
            or citation.chunk_id in forbidden_chunks
            for citation in citations
        )

    return {
        "case": case.id,
        "expected": case.relevant,
        "returned_documents": [citation.document_id for citation in returned],
        "returned_at_3": min(K, len(result.recommendations)),
        "hits_at_3": hits,
        "relevant_documents_at_3": relevant_documents_at_3,
        "reciprocal_rank": reciprocal_rank,
        "citations_returned": len(returned),
        "citations_exact": sum(_source_matches(c, catalog.get(c.document_id)) for c in returned),
        "unauthorized_response_citations": leaks(returned),
        "unauthorized_explanation_citations": leaks([citation for item in explained for citation in item.citations]),
        "unauthorized_response_scopes": sum(item.scope not in EXPECTED_SCOPES for item in result.recommendations),
        "unauthorized_explanation_scopes": sum(item.scope not in EXPECTED_SCOPES for item in explained),
        "duplicate_recommendations": duplicates,
        "correct_no_match": not result.recommendations if not case.relevant else None,
    }


def run_evaluation(
    cases: tuple[Case, ...] = CASES, *, repeats: int = 10, dataset_label: str = "Manually labeled synthetic discovery fixtures",
) -> dict:
    if repeats < 1 or not cases:
        raise ValueError("Evaluation requires at least one case and one repeat.")
    results = []
    latency_ms = []
    authorization = FixtureAuthorization({ACCESS.principal_id: EXPECTED_SCOPES | {FOREIGN_ATLAS}})
    for case in cases:
        retrieval = UnfilteredRetrieval(tuple(_candidate(record) for record in case.candidates))
        explanation = AuditedExplanation()
        issue = CurrentIssue(scope=ORION, text=case.issue)
        service = DiscoveryService(
            mode="fixture", retrieval=retrieval, authorization=authorization,
            understanding=KeywordIssueUnderstanding(), explanation=explanation,
        )
        for repeat in range(repeats):
            explanation.candidates.clear()
            start = perf_counter_ns()
            result = service.discover(issue, ACCESS)
            latency_ms.append((perf_counter_ns() - start) / 1_000_000)
            if repeat == 0:
                metrics = _score_case(case, result, explanation.candidates)
                metrics["unexpected_requested_scopes"] = len(retrieval.requested_scopes - EXPECTED_SCOPES)
                results.append(metrics)

    positives = [row for row in results if row["expected"]]
    negatives = [row for row in results if not row["expected"]]
    count = sum(row["citations_returned"] for row in results)
    returned_at_3 = sum(row["returned_at_3"] for row in results)
    return {
        "dataset": dataset_label,
        "cases": len(results),
        "answerable_cases": len(positives),
        "no_match_cases": len(negatives),
        # Score abstention separately. The fixed-k all-case view assigns zero to every no-match case.
        "precision_at_3": mean(row["hits_at_3"] / K for row in positives) if positives else None,
        "precision_at_3_all_cases": mean(row["hits_at_3"] / K for row in results),
        "precision_at_3_ceiling": mean(min(K, len(row["expected"])) / K for row in positives) if positives else None,
        "precision_among_returned_at_3": sum(row["hits_at_3"] for row in results) / returned_at_3
        if returned_at_3 else None,
        "recall_at_3": mean(row["relevant_documents_at_3"] / len(row["expected"]) for row in positives)
        if positives else None,
        "mean_reciprocal_rank": mean(row["reciprocal_rank"] for row in positives) if positives else None,
        "citation_metadata_exact_match_rate": sum(row["citations_exact"] for row in results) / count if count else None,
        "citations_returned": count,
        "unauthorized_response_citations": sum(row["unauthorized_response_citations"] for row in results),
        "unauthorized_explanation_citations": sum(row["unauthorized_explanation_citations"] for row in results),
        "unauthorized_response_scopes": sum(row["unauthorized_response_scopes"] for row in results),
        "unauthorized_explanation_scopes": sum(row["unauthorized_explanation_scopes"] for row in results),
        "unexpected_requested_scopes": sum(row["unexpected_requested_scopes"] for row in results),
        "duplicate_recommendations": sum(row["duplicate_recommendations"] for row in results),
        "correct_no_match_rate": mean(row["correct_no_match"] for row in negatives) if negatives else None,
        "fixture_latency_ms": {
            "samples": len(latency_ms), "median": median(latency_ms),
            "p95": sorted(latency_ms)[ceil(len(latency_ms) * 0.95) - 1], "max": max(latency_ms),
        },
        "case_results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=10, help="Discover calls per scenario for latency sampling.")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--holdout", action="store_true", help="Run the Phase 7.4 synthetic paraphrases.")
    selection.add_argument("--independent", action="store_true", help="Run the backend handoff synthetic cases.")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.holdout:
        report = run_evaluation(HOLDOUT_CASES, repeats=args.repeats, dataset_label="Synthetic paraphrase holdout")
    elif args.independent:
        report = run_evaluation(INDEPENDENT_CASES, repeats=args.repeats, dataset_label="Independent backend handoff fixtures")
    else:
        report = run_evaluation(repeats=args.repeats)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

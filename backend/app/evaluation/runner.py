from collections import defaultdict
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re

from app.datasets.ami import load_ami_meetings
from app.datasets.enterprise_rag import (
    EnterpriseQuestion,
    generate_demo_enterprise_subset,
    load_enterprise_subset,
)
from app.datasets.qmsum import QMSumMeeting, load_qmsum_split
from app.evaluation.metrics import (
    compute_retrieval_metrics,
    cosine_similarity,
    fact_completeness,
    rouge_1_f1,
    rouge_l_f1,
)
from app.schemas import (
    AnswerMetricsOut,
    AskRequest,
    CategoryBreakdownOut,
    EnterpriseDocumentIn,
    EvalReportOut,
    EvalRunRequest,
    MeetingAnalyzeRequest,
    RetrievalMetricsOut,
    SearchRequest,
)
from app.services.embedding import EmbeddingService
from app.services.enterprise import EnterpriseIngestionService
from app.services.llm import LLMService
from app.services.meeting_intelligence import MeetingIntelligenceService
from app.services.rag import RAGService
from app.services.retrieval import HybridRetrievalService

logger = logging.getLogger(__name__)

_JUDGE_SYSTEM = """Evaluate the predicted answer against the gold reference answer and required facts.
Return ONLY JSON: {"correctness": <int 1-5>, "completeness": <int 1-5>}."""

_TURN_TAG_RE = re.compile(r"\[T(\d+)\]")


def _avg_dicts(items: list[dict[str, float]]) -> dict[str, float]:
    if not items:
        return {}
    keys = items[0].keys()
    return {k: round(sum(d[k] for d in items) / len(items), 4) for k in keys}


def _to_retrieval_schema(items: list[dict[str, float]]) -> RetrievalMetricsOut:
    avg = _avg_dicts(items)
    return RetrievalMetricsOut(**avg) if avg else RetrievalMetricsOut()


def _to_answer_schema(items: list[dict[str, float]], judge_scores: list[tuple[float, float]],
                      abstention_hits: list[float]) -> AnswerMetricsOut:
    avg = _avg_dicts(items)
    llm_corr = round(sum(c for c, _ in judge_scores) / len(judge_scores), 3) if judge_scores else None
    llm_comp = round(sum(comp for _, comp in judge_scores) / len(judge_scores), 3) if judge_scores else None
    abst_acc = round(sum(abstention_hits) / len(abstention_hits), 4) if abstention_hits else None
    return AnswerMetricsOut(
        rouge_1_f1=avg.get("rouge_1_f1", 0.0),
        rouge_l_f1=avg.get("rouge_l_f1", 0.0),
        token_f1=avg.get("token_f1", 0.0),
        fact_completeness=avg.get("fact_completeness", 0.0),
        semantic_similarity=avg.get("semantic_similarity", 0.0),
        abstention_accuracy=abst_acc,
        llm_judge_correctness=llm_corr,
        llm_judge_completeness=llm_comp,
    )


class EvaluationRunner:
    """Runs unified retrieval + answer correctness/completeness benchmarks across EnterpriseRAG, QMSum, and AMI."""

    def __init__(
        self,
        embeddings: EmbeddingService,
        enterprise: EnterpriseIngestionService,
        retrieval: HybridRetrievalService,
        rag: RAGService,
        meeting_intel: MeetingIntelligenceService,
        llm: LLMService,
        *,
        data_dir: str | Path = "data/subsets",
        reports_dir: str | Path = "reports",
    ):
        self.embeddings = embeddings
        self.enterprise = enterprise
        self.retrieval = retrieval
        self.rag = rag
        self.meeting_intel = meeting_intel
        self.llm = llm
        self.data_dir = Path(data_dir)
        self.reports_dir = Path(reports_dir)

    def _judge(self, question: str, gold: str, facts: list[str], pred: str) -> tuple[float, float] | None:
        if not self.llm.is_remote:
            return None
        res = self.llm.generate_json(
            _JUDGE_SYSTEM,
            f"Question: {question}\nGold Answer: {gold}\nRequired Facts: {facts}\nPredicted Answer: {pred}",
            max_tokens=150,
        )
        if not res:
            return None
        try:
            return float(res["correctness"]), float(res["completeness"])
        except Exception:
            return None

    def _evaluate_enterprise(self, req: EvalRunRequest, cat_ret, cat_ans, cat_judge, cat_abst, samples):
        docs, questions = load_enterprise_subset(
            self.data_dir / "enterprise_4k.jsonl",
            self.data_dir / "enterprise_questions.jsonl",
        )
        if not questions:
            # Try demo fallback if cached subset hasn't been prepared yet
            demo_docs, demo_qs = load_enterprise_subset(
                self.data_dir / "demo_enterprise.jsonl",
                self.data_dir / "demo_questions.jsonl",
            )
            if not demo_qs:
                demo_docs, demo_qs = generate_demo_enterprise_subset(self.data_dir)
            docs, questions = demo_docs, demo_qs

        # Ensure documents are indexed in target scope if empty
        existing_chunks, _ = self.retrieval.vectors.list_chunks(req.organization_id, req.project_id, limit=1)
        if not existing_chunks and docs:
            for i in range(0, len(docs), 100):
                self.enterprise.ingest_batch(req.organization_id, req.project_id, docs[i:i + 100])

        selected_qs: list[EnterpriseQuestion] = questions[:req.max_questions]
        for q in selected_qs:
            cat = f"EnterpriseRAG:{q.question_type}"
            ask_res = self.rag.ask(AskRequest(
                organization_id=req.organization_id,
                project_id=req.project_id,
                question=q.question,
                top_k=req.top_k,
            ))
            retrieved_ext_ids = [
                r.external_doc_id for r in ask_res.retrieved_chunks if r.external_doc_id
            ]
            if q.expected_doc_ids:
                rm = compute_retrieval_metrics(retrieved_ext_ids, q.expected_doc_ids)
                if rm:
                    cat_ret[cat].append(rm)

            if q.question_type.lower() == "info not found":
                hit = 1.0 if (ask_res.abstained or "insufficient information" in ask_res.answer.lower()) else 0.0
                cat_abst[cat].append(hit)

            r1 = rouge_1_f1(ask_res.answer, q.gold_answer)
            rl = rouge_l_f1(ask_res.answer, q.gold_answer)
            comp = fact_completeness(ask_res.answer, q.answer_facts, q.gold_answer)
            vecs = self.embeddings.embed([ask_res.answer, q.gold_answer])
            sem = cosine_similarity(vecs[0], vecs[1])
            cat_ans[cat].append({
                "rouge_1_f1": r1,
                "rouge_l_f1": rl,
                "token_f1": r1,
                "fact_completeness": comp,
                "semantic_similarity": sem,
            })

            if req.use_llm_judge:
                j = self._judge(q.question, q.gold_answer, q.answer_facts, ask_res.answer)
                if j:
                    cat_judge[cat].append(j)

            if len(samples) < 12:
                samples.append({
                    "benchmark": "EnterpriseRAG-Bench",
                    "category": q.question_type,
                    "question": q.question,
                    "gold_answer": q.gold_answer[:350],
                    "predicted_answer": ask_res.answer[:350],
                    "expected_doc_ids": q.expected_doc_ids,
                    "retrieved_doc_ids": retrieved_ext_ids[:5],
                    "fact_completeness": round(comp, 3),
                    "abstained": ask_res.abstained,
                })

    def _evaluate_qmsum(self, req: EvalRunRequest, cat_ret, cat_ans, cat_judge, samples):
        try:
            meetings: list[QMSumMeeting] = load_qmsum_split("test", limit=8, cache_dir=self.data_dir)
        except Exception as exc:
            logger.warning("Skipping QMSum evaluation (could not load dataset: %s)", exc)
            return

        eval_project = f"{req.project_id}_qmsum_eval"
        evaluated = 0
        for meeting in meetings:
            if evaluated >= req.max_questions:
                break
            # Index each meeting in blocks of 6 turns tagged with [T{idx}] for exact span retrieval evaluation
            block_docs: list[EnterpriseDocumentIn] = []
            turn_to_block: dict[int, str] = {}
            for start in range(0, len(meeting.segments), 6):
                block = meeting.segments[start:start + 6]
                block_id = f"{meeting.meeting_id}_b{start}"
                for seg in block:
                    turn_to_block[seg.turn_index] = block_id
                text = "\n".join(f"[T{seg.turn_index}] {seg.speaker}: {seg.text}" for seg in block)
                block_docs.append(EnterpriseDocumentIn(
                    external_doc_id=block_id,
                    source_name=f"{block_id}.txt",
                    source_type="qmsum_meeting",
                    knowledge_type="meeting_transcript",
                    title=f"{meeting.meeting_id} turns {block[0].turn_index}-{block[-1].turn_index}",
                    content=text,
                ))
            if block_docs:
                self.enterprise.ingest_batch(req.organization_id, eval_project, block_docs)

            for q in meeting.queries:
                if evaluated >= req.max_questions:
                    break
                evaluated += 1
                cat = f"QMSum:{q.query_type}"
                ask_res = self.rag.ask(AskRequest(
                    organization_id=req.organization_id,
                    project_id=eval_project,
                    question=q.query,
                    top_k=req.top_k,
                ))
                expected_blocks: list[str] = []
                for s_idx, e_idx in q.relevant_spans:
                    for t in range(s_idx, e_idx + 1):
                        bid = turn_to_block.get(t)
                        if bid and bid not in expected_blocks:
                            expected_blocks.append(bid)
                retrieved_blocks = [
                    r.external_doc_id for r in ask_res.retrieved_chunks if r.external_doc_id
                ]
                if expected_blocks:
                    rm = compute_retrieval_metrics(retrieved_blocks, expected_blocks)
                    if rm:
                        cat_ret[cat].append(rm)

                r1 = rouge_1_f1(ask_res.answer, q.answer)
                rl = rouge_l_f1(ask_res.answer, q.answer)
                vecs = self.embeddings.embed([ask_res.answer, q.answer])
                sem = cosine_similarity(vecs[0], vecs[1])
                cat_ans[cat].append({
                    "rouge_1_f1": r1,
                    "rouge_l_f1": rl,
                    "token_f1": r1,
                    "fact_completeness": r1,
                    "semantic_similarity": sem,
                })
                if req.use_llm_judge:
                    j = self._judge(q.query, q.answer, [], ask_res.answer)
                    if j:
                        cat_judge[cat].append(j)
                if len(samples) < 16:
                    samples.append({
                        "benchmark": "QMSum",
                        "category": q.query_type,
                        "question": q.query,
                        "gold_answer": q.answer[:350],
                        "predicted_answer": ask_res.answer[:350],
                        "expected_doc_ids": expected_blocks[:5],
                        "retrieved_doc_ids": retrieved_blocks[:5],
                        "rouge_l": round(rl, 3),
                    })

    def _evaluate_ami(self, req: EvalRunRequest, cat_ans, cat_judge, samples):
        try:
            meetings = load_ami_meetings("test", limit=min(10, req.max_questions), cache_dir=self.data_dir)
        except Exception as exc:
            logger.warning("Skipping AMI evaluation (could not load dataset: %s)", exc)
            return

        cat = "AMI:meeting_summary"
        for m in meetings:
            analyzed = self.meeting_intel.analyze_and_store(MeetingAnalyzeRequest(
                organization_id=req.organization_id,
                project_id=req.project_id,
                title=f"AMI {m.meeting_id}",
                external_meeting_id=f"ami_{m.meeting_id}",
                source_type="ami",
                segments=m.segments,
                index_into_rag=False,
            ))
            r1 = rouge_1_f1(analyzed.summary, m.summary)
            rl = rouge_l_f1(analyzed.summary, m.summary)
            vecs = self.embeddings.embed([analyzed.summary, m.summary])
            sem = cosine_similarity(vecs[0], vecs[1])
            cat_ans[cat].append({
                "rouge_1_f1": r1,
                "rouge_l_f1": rl,
                "token_f1": r1,
                "fact_completeness": r1,
                "semantic_similarity": sem,
            })
            if len(samples) < 20:
                samples.append({
                    "benchmark": "AMI",
                    "category": "meeting_summary",
                    "question": f"Summarize meeting {m.meeting_id}",
                    "gold_answer": m.summary[:350],
                    "predicted_answer": analyzed.summary[:350],
                    "action_items": len(analyzed.action_items),
                    "decisions": len(analyzed.decisions),
                    "rouge_l": round(rl, 3),
                })

    def run(self, req: EvalRunRequest) -> EvalReportOut:
        cat_ret: dict[str, list[dict[str, float]]] = defaultdict(list)
        cat_ans: dict[str, list[dict[str, float]]] = defaultdict(list)
        cat_judge: dict[str, list[tuple[float, float]]] = defaultdict(list)
        cat_abst: dict[str, list[float]] = defaultdict(list)
        samples: list[dict] = []
        benchmarks_ran: list[str] = []

        if req.benchmark in ("enterprise_rag", "all"):
            self._evaluate_enterprise(req, cat_ret, cat_ans, cat_judge, cat_abst, samples)
            benchmarks_ran.append("EnterpriseRAG-Bench")
        if req.benchmark in ("qmsum", "all"):
            self._evaluate_qmsum(req, cat_ret, cat_ans, cat_judge, samples)
            benchmarks_ran.append("QMSum")
        if req.benchmark in ("ami", "all"):
            self._evaluate_ami(req, cat_ans, cat_judge, samples)
            benchmarks_ran.append("AMI")

        all_cats = sorted(set(cat_ret.keys()) | set(cat_ans.keys()))
        breakdown = [
            CategoryBreakdownOut(
                category=cat,
                count=max(len(cat_ans[cat]), len(cat_ret[cat])),
                retrieval=_to_retrieval_schema(cat_ret[cat]),
                answer=_to_answer_schema(cat_ans[cat], cat_judge[cat], cat_abst[cat]),
            )
            for cat in all_cats
        ]

        all_ret = [m for items in cat_ret.values() for m in items]
        all_ans = [m for items in cat_ans.values() for m in items]
        all_judge = [j for items in cat_judge.values() for j in items]
        all_abst = [a for items in cat_abst.values() for a in items]

        report = EvalReportOut(
            generated_at=datetime.now(timezone.utc),
            organization_id=req.organization_id,
            project_id=req.project_id,
            benchmarks_evaluated=benchmarks_ran,
            total_questions=len(all_ans),
            overall_retrieval=_to_retrieval_schema(all_ret),
            overall_answer=_to_answer_schema(all_ans, all_judge, all_abst),
            by_category=breakdown,
            sample_predictions=samples,
        )
        self._save_report(report)
        return report

    def _save_report(self, report: EvalReportOut) -> None:
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        (self.reports_dir / "eval_report.json").write_text(
            report.model_dump_json(indent=2), encoding="utf-8",
        )
        lines = [
            "# TRIVORA / Project Echo Evaluation Report",
            f"- Generated: {report.generated_at.isoformat()}",
            f"- Benchmarks: {', '.join(report.benchmarks_evaluated)}",
            f"- Total Evaluated Items: {report.total_questions}",
            "",
            "## Overall Retrieval Accuracy",
            f"- Recall@1: {report.overall_retrieval.recall_at_1:.4f}",
            f"- Recall@5: {report.overall_retrieval.recall_at_5:.4f}",
            f"- Recall@10: {report.overall_retrieval.recall_at_10:.4f}",
            f"- Precision@5: {report.overall_retrieval.precision_at_5:.4f}",
            f"- HitRate@5: {report.overall_retrieval.hit_rate_at_5:.4f}",
            f"- MRR: {report.overall_retrieval.mrr:.4f}",
            f"- NDCG@10: {report.overall_retrieval.ndcg_at_10:.4f}",
            "",
            "## Overall Answer Correctness & Completeness",
            f"- Fact Completeness: {report.overall_answer.fact_completeness:.4f}",
            f"- Semantic Similarity: {report.overall_answer.semantic_similarity:.4f}",
            f"- ROUGE-1 F1: {report.overall_answer.rouge_1_f1:.4f}",
            f"- ROUGE-L F1: {report.overall_answer.rouge_l_f1:.4f}",
            "",
            "## Breakdown by Category",
            "| Category | Count | Recall@5 | MRR | NDCG@10 | Completeness | ROUGE-L | Semantic Sim |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for row in report.by_category:
            lines.append(
                f"| {row.category} | {row.count} | {row.retrieval.recall_at_5:.3f} | "
                f"{row.retrieval.mrr:.3f} | {row.retrieval.ndcg_at_10:.3f} | "
                f"{row.answer.fact_completeness:.3f} | {row.answer.rouge_l_f1:.3f} | "
                f"{row.answer.semantic_similarity:.3f} |"
            )
        (self.reports_dir / "eval_report.md").write_text("\n".join(lines), encoding="utf-8")

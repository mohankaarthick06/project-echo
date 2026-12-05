import argparse
import json
import logging
from pathlib import Path

from app.config import Settings
from app.datasets.ami import load_ami_meetings
from app.datasets.enterprise_rag import (
    DEFAULT_QUOTAS,
    build_coherent_enterprise_subset,
    generate_demo_enterprise_subset,
    load_enterprise_subset,
)
from app.datasets.qmsum import load_qmsum_split
from app.db import Base, make_sessions
from app.evaluation.runner import EvaluationRunner
from app.schemas import EvalRunRequest, MeetingAnalyzeRequest
from app.services.bm25 import BM25Service
from app.services.embedding import EmbeddingService
from app.services.enterprise import EnterpriseIngestionService
from app.services.llm import LLMService
from app.services.meeting_intelligence import MeetingIntelligenceService
from app.services.rag import RAGService
from app.services.retrieval import HybridRetrievalService
from app.services.text import TextChunker, TextCleaner
from app.services.vectors import QdrantService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("trivora.cli")


def _build_services(settings: Settings):
    sessions = make_sessions(settings.resolved_database_url())
    Base.metadata.create_all(sessions.kw["bind"])
    vectors = QdrantService.from_settings(settings)
    embeddings = EmbeddingService(
        settings.embedding_model,
        settings.embedding_dimension,
        settings.embedding_batch_size,
        backend=settings.embedding_backend,
    )
    chunker = TextChunker(settings.chunk_size, settings.chunk_overlap, TextCleaner())
    bm25 = BM25Service()
    enterprise = EnterpriseIngestionService(sessions, chunker, embeddings, vectors, bm25)
    retrieval = HybridRetrievalService(sessions, embeddings, vectors, bm25, hybrid_alpha=settings.hybrid_alpha)
    llm = LLMService(settings)
    rag = RAGService(retrieval, llm)
    meetings = MeetingIntelligenceService(sessions, llm, enterprise)
    evaluator = EvaluationRunner(
        embeddings,
        enterprise,
        retrieval,
        rag,
        meetings,
        llm,
        data_dir=Path(settings.local_data_dir) / "subsets",
        reports_dir=Path(settings.local_data_dir) / "reports",
    )
    return sessions, vectors, enterprise, meetings, evaluator


def main() -> None:
    parser = argparse.ArgumentParser(description="TRIVORA / Project Echo dataset, ingestion, and evaluation CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    prep = sub.add_parser("prepare-datasets", help="Download and prepare coherent EnterpriseRAG, AMI, and QMSum subsets")
    prep.add_argument("--max-scan", type=int, default=80000)
    prep.add_argument("--scale", type=float, default=1.0, help="Scale factor for 4,000-doc quotas (e.g., 0.1 for 400 docs)")
    prep.add_argument("--skip-qmsum", action="store_true")
    prep.add_argument("--skip-ami", action="store_true")

    ing_ent = sub.add_parser("ingest-enterprise", help="Ingest the cached EnterpriseRAG-Bench subset (or demo corpus)")
    ing_ent.add_argument("--org", default="org_demo")
    ing_ent.add_argument("--project", default="project_echo")
    ing_ent.add_argument("--batch-size", type=int, default=100)
    ing_ent.add_argument("--demo", action="store_true", help="Use built-in offline demo corpus")

    ing_ami = sub.add_parser("ingest-ami", help="Ingest AMI meetings and extract meeting intelligence")
    ing_ami.add_argument("--org", default="org_demo")
    ing_ami.add_argument("--project", default="project_echo")
    ing_ami.add_argument("--split", default="test")
    ing_ami.add_argument("--limit", type=int, default=10)

    ev = sub.add_parser("evaluate", help="Run evaluation on EnterpriseRAG-Bench, QMSum, and AMI")
    ev.add_argument("--org", default="org_demo")
    ev.add_argument("--project", default="project_echo")
    ev.add_argument("--benchmark", choices=["enterprise_rag", "qmsum", "ami", "all"], default="all")
    ev.add_argument("--max-questions", type=int, default=50)
    ev.add_argument("--top-k", type=int, default=10)
    ev.add_argument("--llm-judge", action="store_true")

    args = parser.parse_args()
    settings = Settings()
    subsets_dir = Path(settings.local_data_dir) / "subsets"

    if args.command == "prepare-datasets":
        quotas = {k: max(1, int(round(v * args.scale))) for k, v in DEFAULT_QUOTAS.items()}
        manifest = build_coherent_enterprise_subset(
            subsets_dir, quotas=quotas, max_scan_docs=args.max_scan,
        )
        print("EnterpriseRAG-Bench subset:", json.dumps(manifest, indent=2))
        if not args.skip_ami:
            ami_test = load_ami_meetings("test", cache_dir=subsets_dir)
            print(f"AMI test meetings cached: {len(ami_test)}")
        if not args.skip_qmsum:
            qm_test = load_qmsum_split("test", cache_dir=subsets_dir)
            print(f"QMSum test meetings cached: {len(qm_test)}")
        return

    sessions, vectors, enterprise, meetings, evaluator = _build_services(settings)
    try:
        if args.command == "ingest-enterprise":
            if args.demo:
                docs, _ = generate_demo_enterprise_subset(subsets_dir)
            else:
                docs, _ = load_enterprise_subset(
                    subsets_dir / "enterprise_4k.jsonl",
                    subsets_dir / "enterprise_questions.jsonl",
                )
                if not docs:
                    logger.info("No cached enterprise_4k.jsonl found; generating built-in demo corpus.")
                    docs, _ = generate_demo_enterprise_subset(subsets_dir)
            total_new = 0
            total_chunks = 0
            for i in range(0, len(docs), args.batch_size):
                res = enterprise.ingest_batch(args.org, args.project, docs[i:i + args.batch_size])
                total_new += res.ingested_count
                total_chunks += res.total_chunks
                logger.info("Processed %d/%d enterprise documents...", min(i + args.batch_size, len(docs)), len(docs))
            print(json.dumps({"ingested": total_new, "total_docs": len(docs), "total_chunks": total_chunks}, indent=2))

        elif args.command == "ingest-ami":
            ami_list = load_ami_meetings(args.split, limit=args.limit, cache_dir=subsets_dir)
            for m in ami_list:
                meetings.analyze_and_store(MeetingAnalyzeRequest(
                    organization_id=args.org,
                    project_id=args.project,
                    title=f"AMI Meeting {m.meeting_id}",
                    external_meeting_id=f"ami_{m.meeting_id}",
                    source_type="ami",
                    segments=m.segments,
                    index_into_rag=True,
                ))
            print(json.dumps({"ingested_ami_meetings": len(ami_list)}, indent=2))

        elif args.command == "evaluate":
            report = evaluator.run(EvalRunRequest(
                organization_id=args.org,
                project_id=args.project,
                benchmark=args.benchmark,
                max_questions=args.max_questions,
                top_k=args.top_k,
                use_llm_judge=args.llm_judge,
            ))
            print(report.model_dump_json(indent=2))
    finally:
        vectors.client.close()
        sessions.kw["bind"].dispose()


if __name__ == "__main__":
    main()

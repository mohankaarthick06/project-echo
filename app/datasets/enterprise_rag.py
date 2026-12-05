from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import json
import logging
from pathlib import Path
import re
from typing import Any

from app.schemas import EnterpriseDocumentIn

logger = logging.getLogger(__name__)

# Hackathon recommended initial prototype counts (total = 4,000)
DEFAULT_QUOTAS: dict[str, int] = {
    "email": 1000,
    "slack_message": 2000,
    "meeting_transcript": 100,
    "project_document": 300,
    "technical_discussion": 300,
    "project_ticket": 200,
    "knowledge_base": 100,
}

SOURCE_TO_KNOWLEDGE_TYPE: dict[str, str] = {
    "gmail": "email",
    "email": "email",
    "outlook": "email",
    "slack": "slack_message",
    "fireflies": "meeting_transcript",
    "meeting": "meeting_transcript",
    "gong": "meeting_transcript",
    "google_drive": "project_document",
    "google drive": "project_document",
    "gdrive": "project_document",
    "drive": "project_document",
    "google_docs": "project_document",
    "hubspot": "project_document",
    "notion": "project_document",
    "github": "technical_discussion",
    "gitlab": "technical_discussion",
    "jira": "project_ticket",
    "linear": "project_ticket",
    "asana": "project_ticket",
    "confluence": "knowledge_base",
    "wiki": "knowledge_base",
}

_DSID_RE = re.compile(r"\bdsid_[A-Za-z0-9_-]+\b")
_TICKET_RE = re.compile(r"\b[A-Z]{2,8}-\d{1,5}\b")


@dataclass
class EnterpriseQuestion:
    question_id: str
    question_type: str
    source_types: list[str]
    question: str
    expected_doc_ids: list[str]
    gold_answer: str
    answer_facts: list[str]


def map_source_to_knowledge_type(source_type: str) -> str:
    norm = (source_type or "general").strip().lower()
    if norm in SOURCE_TO_KNOWLEDGE_TYPE:
        return SOURCE_TO_KNOWLEDGE_TYPE[norm]
    if "mail" in norm:
        return "email"
    if "slack" in norm or "chat" in norm:
        return "slack_message"
    if "meet" in norm or "fireflies" in norm or "transcript" in norm:
        return "meeting_transcript"
    if "git" in norm or "pr" in norm or "discussion" in norm:
        return "technical_discussion"
    if "jira" in norm or "linear" in norm or "ticket" in norm or "issue" in norm:
        return "project_ticket"
    if "confluence" in norm or "wiki" in norm or "kb" in norm:
        return "knowledge_base"
    if "drive" in norm or "doc" in norm or "hubspot" in norm:
        return "project_document"
    return "project_document"


def _parse_metadata(raw_meta: Any) -> dict[str, Any]:
    if isinstance(raw_meta, dict):
        return raw_meta
    if isinstance(raw_meta, str) and raw_meta.strip():
        try:
            parsed = json.loads(raw_meta)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {"raw_metadata": raw_meta}
    return {}


def _extract_references(text: str, meta: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    refs.extend(_DSID_RE.findall(text))
    refs.extend(_TICKET_RE.findall(text))
    for key in ("thread_id", "parent_id", "reply_to", "ticket_id", "linked_docs", "references"):
        val = meta.get(key)
        if isinstance(val, str) and val:
            refs.append(val)
        elif isinstance(val, list):
            refs.extend(str(v) for v in val if v)
    # Preserve order while deduplicating
    return list(dict.fromkeys(refs))


def _row_to_enterprise_doc(row: dict[str, Any]) -> EnterpriseDocumentIn:
    doc_id = str(row.get("doc_id") or row.get("id") or "")
    source_type = str(row.get("source_type") or row.get("source") or "general").strip().lower().replace(" ", "_")
    knowledge_type = map_source_to_knowledge_type(source_type)
    title = str(row.get("title") or "").strip()
    content = str(row.get("content") or row.get("text") or row.get("body") or "").strip()
    meta = _parse_metadata(row.get("metadata"))
    author = row.get("author") or meta.get("author") or meta.get("sender") or meta.get("from") or meta.get("user")
    channel = (
        row.get("channel")
        or meta.get("channel")
        or meta.get("channel_name")
        or meta.get("thread_id")
        or meta.get("repository")
        or meta.get("project")
    )
    ts = row.get("timestamp") or row.get("created_at") or meta.get("timestamp") or meta.get("date") or meta.get("created_at")
    refs = _extract_references(f"{title}\n{content}", meta)
    if doc_id and doc_id in refs:
        refs = [r for r in refs if r != doc_id]
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", doc_id or title or source_type).strip("_")[:120]
    source_name = f"{source_type}_{safe_name}.txt"
    return EnterpriseDocumentIn(
        external_doc_id=doc_id or None,
        source_name=source_name,
        source_type=source_type,
        knowledge_type=knowledge_type,
        title=title or source_name,
        content=content or title or "(empty)",
        author=str(author) if author else None,
        channel_or_thread=str(channel) if channel else None,
        timestamp=str(ts) if ts else None,
        references=refs,
        metadata=meta,
    )


def _row_to_question(row: dict[str, Any]) -> EnterpriseQuestion:
    expected = row.get("expected_doc_ids") or []
    if isinstance(expected, str):
        try:
            expected = json.loads(expected)
        except json.JSONDecodeError:
            expected = [expected] if expected else []
    facts = row.get("answer_facts") or []
    if isinstance(facts, str):
        try:
            facts = json.loads(facts)
        except json.JSONDecodeError:
            facts = [facts] if facts else []
    st = row.get("source_types") or []
    if isinstance(st, str):
        st = [st]
    return EnterpriseQuestion(
        question_id=str(row.get("question_id") or row.get("id") or ""),
        question_type=str(row.get("question_type") or "Basic"),
        source_types=[str(x) for x in st],
        question=str(row.get("question") or ""),
        expected_doc_ids=[str(x) for x in expected],
        gold_answer=str(row.get("gold_answer") or row.get("answer") or ""),
        answer_facts=[str(x) for x in facts],
    )


def build_coherent_enterprise_subset(
    output_dir: str | Path = "data/subsets",
    *,
    quotas: dict[str, int] | None = None,
    max_scan_docs: int = 80_000,
    streaming: bool = True,
) -> dict[str, Any]:
    """Selects a coherent ~4,000-doc subset from onyx-dot-app/EnterpriseRAG-Bench preserving references."""
    from datasets import load_dataset

    quotas = dict(quotas or DEFAULT_QUOTAS)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    docs_file = out_path / "enterprise_4k.jsonl"
    questions_file = out_path / "enterprise_questions.jsonl"
    manifest_file = out_path / "enterprise_manifest.json"

    logger.info("Loading EnterpriseRAG-Bench questions...")
    q_ds = load_dataset("onyx-dot-app/EnterpriseRAG-Bench", "questions")
    q_split_name = "test" if "test" in q_ds else next(iter(q_ds.keys()))
    questions = [_row_to_question(row) for row in q_ds[q_split_name]]

    seed_doc_ids: set[str] = {
        did for q in questions for did in q.expected_doc_ids if did
    }
    logger.info("Found %d questions referencing %d unique seed doc IDs.", len(questions), len(seed_doc_ids))

    logger.info("Streaming EnterpriseRAG-Bench documents (max_scan=%d)...", max_scan_docs)
    doc_ds = load_dataset("onyx-dot-app/EnterpriseRAG-Bench", "documents", streaming=streaming)
    split_name = "train" if "train" in doc_ds else next(iter(doc_ds.keys()))
    stream = doc_ds[split_name]

    seed_docs: dict[str, EnterpriseDocumentIn] = {}
    linked_ids: set[str] = set()
    seed_channels: set[str] = set()
    seed_authors: set[str] = set()
    buckets: dict[str, list[EnterpriseDocumentIn]] = defaultdict(list)

    scanned = 0
    for row in stream:
        scanned += 1
        doc = _row_to_enterprise_doc(row)
        ext_id = doc.external_doc_id or ""
        kt = doc.knowledge_type

        if ext_id and ext_id in seed_doc_ids:
            seed_docs[ext_id] = doc
            linked_ids.update(doc.references)
            if doc.channel_or_thread:
                seed_channels.add(doc.channel_or_thread)
            if doc.author:
                seed_authors.add(doc.author)
        elif ext_id and ext_id in linked_ids:
            seed_docs[ext_id] = doc
        else:
            quota = quotas.get(kt, 0)
            if quota > 0:
                is_coherent = bool(
                    (doc.channel_or_thread and doc.channel_or_thread in seed_channels)
                    or (doc.author and doc.author in seed_authors)
                    or any(r in seed_doc_ids or r in linked_ids for r in doc.references)
                )
                # Prefer coherent records once we have plenty of candidates
                if is_coherent or len(buckets[kt]) < quota:
                    if is_coherent and len(buckets[kt]) >= quota:
                        # Replace a non-coherent tail item to maximize graph density
                        buckets[kt].insert(0, doc)
                        buckets[kt] = buckets[kt][:quota]
                    else:
                        buckets[kt].append(doc)

        all_seeds_found = len(seed_docs) >= len(seed_doc_ids) and len(seed_doc_ids) > 0
        all_quotas_full = all(len(buckets[k]) >= v for k, v in quotas.items())
        if (all_seeds_found and all_quotas_full) or scanned >= max_scan_docs:
            break

    # Assemble final coherent subset: seed + linked docs first, then fill up to per-type quotas
    selected: dict[str, EnterpriseDocumentIn] = {}
    counts: Counter[str] = Counter()

    for ext_id, doc in seed_docs.items():
        selected[ext_id] = doc
        counts[doc.knowledge_type] += 1

    for kt, quota in quotas.items():
        for doc in buckets[kt]:
            key = doc.external_doc_id or doc.source_name or str(len(selected))
            if key in selected:
                continue
            if counts[kt] >= quota:
                break
            selected[key] = doc
            counts[kt] += 1

    # Filter questions whose expected docs are present (keep Info Not Found / High Level too!)
    selected_ids = {d.external_doc_id for d in selected.values() if d.external_doc_id}
    coherent_questions = [
        q for q in questions
        if not q.expected_doc_ids or all(did in selected_ids for did in q.expected_doc_ids)
    ]

    with docs_file.open("w", encoding="utf-8") as fh:
        for doc in selected.values():
            fh.write(doc.model_dump_json() + "\n")

    with questions_file.open("w", encoding="utf-8") as fh:
        for q in coherent_questions:
            fh.write(json.dumps(asdict(q)) + "\n")

    manifest = {
        "source_dataset": "onyx-dot-app/EnterpriseRAG-Bench",
        "scanned_documents": scanned,
        "selected_documents": len(selected),
        "counts_by_knowledge_type": dict(counts),
        "quotas": quotas,
        "seed_docs_requested": len(seed_doc_ids),
        "seed_docs_found": len(seed_docs),
        "total_questions": len(questions),
        "coherent_questions": len(coherent_questions),
        "docs_file": str(docs_file),
        "questions_file": str(questions_file),
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def load_enterprise_subset(
    docs_path: str | Path = "data/subsets/enterprise_4k.jsonl",
    questions_path: str | Path = "data/subsets/enterprise_questions.jsonl",
) -> tuple[list[EnterpriseDocumentIn], list[EnterpriseQuestion]]:
    docs_file = Path(docs_path)
    q_file = Path(questions_path)
    docs: list[EnterpriseDocumentIn] = []
    questions: list[EnterpriseQuestion] = []
    if docs_file.exists():
        with docs_file.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    docs.append(EnterpriseDocumentIn.model_validate_json(line))
    if q_file.exists():
        with q_file.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    questions.append(EnterpriseQuestion(**json.loads(line)))
    return docs, questions


def generate_demo_enterprise_subset(
    output_dir: str | Path = "data/subsets",
) -> tuple[list[EnterpriseDocumentIn], list[EnterpriseQuestion]]:
    """Generates a self-contained coherent multi-source enterprise corpus for offline/smoke testing."""
    docs = [
        EnterpriseDocumentIn(
            external_doc_id="dsid_email_001",
            source_type="gmail",
            knowledge_type="email",
            title="Q4 Vector Database Migration Approval",
            author="priya.sharma@trivora.io",
            channel_or_thread="thread_q4_migration",
            timestamp="2026-10-12T09:30:00Z",
            references=["dsid_slack_001", "dsid_jira_001", "ECHO-142"],
            content=(
                "Hi team, following our benchmark review, we approved migrating Project Echo from legacy Elastic "
                "to Qdrant 1.15 with 384-dimensional all-MiniLM-L6-v2 embeddings. Cutover deadline is November 15, 2026. "
                "Budget cap is $18,000/year. See ticket ECHO-142 for shard topology."
            ),
        ),
        EnterpriseDocumentIn(
            external_doc_id="dsid_slack_001",
            source_type="slack",
            knowledge_type="slack_message",
            title="#eng-search: Qdrant Latency & Hybrid RRF Update",
            author="marcus.chen@trivora.io",
            channel_or_thread="#eng-search",
            timestamp="2026-10-14T16:15:00Z",
            references=["dsid_email_001", "dsid_gh_001"],
            content=(
                "Update on ECHO-142: Hybrid retrieval combining Qdrant cosine similarity (weight 0.65) and BM25Okapi "
                "with Reciprocal Rank Fusion improved Recall@5 from 0.71 to 0.89 on internal queries. "
                "P95 query latency is 42ms. Note: cutover deadline was moved from November 15 to November 22, 2026 "
                "to allow shadow traffic testing."
            ),
        ),
        EnterpriseDocumentIn(
            external_doc_id="dsid_meeting_001",
            source_type="fireflies",
            knowledge_type="meeting_transcript",
            title="Architecture Sync: Audio Intelligence & Tenant Isolation",
            author="alex.rivera@trivora.io",
            channel_or_thread="Weekly Architecture Sync",
            timestamp="2026-10-18T11:00:00Z",
            references=["dsid_kb_001", "dsid_doc_001"],
            content=(
                "Speaker A (Alex): Let's finalize tenant isolation. Every Qdrant payload must include organization_id, "
                "project_id, and indexed=true.\n"
                "Speaker B (Priya): Agreed. Also, we will integrate Whisper-based audio-to-transcript for meeting recordings, "
                "extracting action items, decisions, and speaker turns automatically.\n"
                "Speaker C (Marcus): Action item for Marcus: deliver the QMSum and EnterpriseRAG evaluation harness by October 28."
            ),
        ),
        EnterpriseDocumentIn(
            external_doc_id="dsid_doc_001",
            source_type="google_drive",
            knowledge_type="project_document",
            title="Project Echo Technical Specification v2",
            author="priya.sharma@trivora.io",
            channel_or_thread="Project Echo Docs",
            timestamp="2026-10-19T14:00:00Z",
            references=["dsid_email_001", "dsid_kb_001"],
            content=(
                "Project Echo supports PDF, DOCX, PPTX, and structured enterprise connectors (Gmail, Slack, Jira, GitHub, "
                "Confluence, Fireflies). Chunking uses 800 Unicode characters with 120 character overlap. "
                "Maximum file upload size is 20 MB and Office decompression limit is 100 MB."
            ),
        ),
        EnterpriseDocumentIn(
            external_doc_id="dsid_gh_001",
            source_type="github",
            knowledge_type="technical_discussion",
            title="PR #88: Deterministic Chunk UUIDs and Atomic Staging",
            author="marcus.chen@trivora.io",
            channel_or_thread="trivora/project-echo#88",
            timestamp="2026-10-20T18:45:00Z",
            references=["dsid_slack_001"],
            content=(
                "We use uuid5(document_uuid, f'{section_index}:{start}') for deterministic chunk IDs. "
                "Chunks are staged in Qdrant with indexed=false, then atomically published by setting indexed=true "
                "after all embedding batches succeed."
            ),
        ),
        EnterpriseDocumentIn(
            external_doc_id="dsid_jira_001",
            source_type="jira",
            knowledge_type="project_ticket",
            title="ECHO-142: Provision Qdrant Collection and Payload Indexes",
            author="devon.patel@trivora.io",
            channel_or_thread="ECHO",
            timestamp="2026-10-13T10:00:00Z",
            references=["dsid_email_001", "dsid_gh_001"],
            content=(
                "Ticket ECHO-142 (Status: In Progress, Assignee: Devon Patel). Create cosine vector collection with "
                "dimension 384 and keyword payload indexes on organization_id, project_id, document_id, and bool index on indexed."
            ),
        ),
        EnterpriseDocumentIn(
            external_doc_id="dsid_kb_001",
            source_type="confluence",
            knowledge_type="knowledge_base",
            title="Runbook: Handling Conflicting Sources and Missing Information",
            author="alex.rivera@trivora.io",
            channel_or_thread="Engineering Runbooks",
            timestamp="2026-10-21T08:00:00Z",
            references=["dsid_doc_001"],
            content=(
                "When organizational sources disagree (for example a Slack update revising a date in an earlier email), "
                "the retrieval assistant must cite both sources and explain the timeline. When no evidence supports a query, "
                "the assistant must abstain rather than fabricate an answer."
            ),
        ),
    ]
    questions = [
        EnterpriseQuestion(
            question_id="demo_q1",
            question_type="Project Related",
            source_types=["gmail", "slack"],
            question="What embedding model, dimension, and Recall@5 improvement were achieved for Project Echo's Qdrant migration?",
            expected_doc_ids=["dsid_email_001", "dsid_slack_001"],
            gold_answer=(
                "Project Echo migrated to Qdrant 1.15 using 384-dimensional all-MiniLM-L6-v2 embeddings. "
                "Hybrid retrieval combining Qdrant cosine similarity and BM25Okapi improved Recall@5 from 0.71 to 0.89."
            ),
            answer_facts=[
                "Qdrant 1.15",
                "384-dimensional",
                "all-MiniLM-L6-v2",
                "Recall@5 improved from 0.71 to 0.89",
            ],
        ),
        EnterpriseQuestion(
            question_id="demo_q2",
            question_type="Conflicting Info",
            source_types=["gmail", "slack"],
            question="What is the cutover deadline for the Qdrant migration?",
            expected_doc_ids=["dsid_email_001", "dsid_slack_001"],
            gold_answer=(
                "The initial approval email stated November 15, 2026, but a later Slack update moved the cutover deadline to November 22, 2026 for shadow traffic testing."
            ),
            answer_facts=[
                "November 15, 2026",
                "November 22, 2026",
            ],
        ),
        EnterpriseQuestion(
            question_id="demo_q3",
            question_type="Basic",
            source_types=["google_drive"],
            question="What chunk size, overlap, and maximum upload size does Project Echo use?",
            expected_doc_ids=["dsid_doc_001"],
            gold_answer="Project Echo uses 800 Unicode characters chunk size, 120 character overlap, and a 20 MB maximum upload size.",
            answer_facts=["800", "120", "20 MB"],
        ),
        EnterpriseQuestion(
            question_id="demo_q4",
            question_type="Info Not Found",
            source_types=[],
            question="What was Trivora's exact revenue in fiscal year 2021 in Japanese Yen?",
            expected_doc_ids=[],
            gold_answer="Insufficient information in the knowledge base.",
            answer_facts=[],
        ),
    ]
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    with (out_path / "demo_enterprise.jsonl").open("w", encoding="utf-8") as fh:
        for d in docs:
            fh.write(d.model_dump_json() + "\n")
    with (out_path / "demo_questions.jsonl").open("w", encoding="utf-8") as fh:
        for q in questions:
            fh.write(json.dumps(asdict(q)) + "\n")
    return docs, questions

from collections import Counter
import json
import re
from uuid import uuid4

from sqlalchemy import select

from app.datasets.ami import parse_dialogue_to_segments
from app.errors import AppError
from app.models import MeetingRecord
from app.schemas import (
    ActionItem, DecisionItem, EnterpriseDocumentIn, MeetingAnalyzeRequest, MeetingOut,
    SpeakerStat, TopicSegment, TranscriptSegment,
)
from app.services.bm25 import tokenize
from app.services.enterprise import EnterpriseIngestionService
from app.services.llm import LLMService

_MEETING_SYSTEM_PROMPT = """You are a Meeting Intelligence analyzer for Project Echo.
Given a meeting transcript with turn numbers and speakers, extract structured JSON with keys:
- "summary": concise 3-5 sentence executive summary covering key discussion, decisions, and next steps.
- "topics": list of objects {"topic": str, "start_turn": int, "end_turn": int, "summary": str}
- "action_items": list of objects {"owner": str, "action": str, "deadline": str|null, "priority": "high"|"medium"|"low", "evidence_turn": int|null}
- "decisions": list of objects {"decision": str, "owner": str|null, "rationale": str|null, "evidence_turn": int|null}
- "open_questions": list of unresolved question strings.
Return ONLY valid JSON."""

_ACTION_PATTERNS = re.compile(
    r"\b(action item|will (?:send|deliver|create|update|review|prepare|follow up|implement|test|check|schedule|share|build)|"
    r"i'll|we'll|need to|needs to|should|assigned to|take care of|by (?:monday|tuesday|wednesday|thursday|friday|tomorrow|next week|eod|end of))\b",
    re.IGNORECASE,
)
_DECISION_PATTERNS = re.compile(
    r"\b(agreed|decided|decision|approved|finalized|confirmed|settled on|we will go with|let's go with|consensus|resolved to)\b",
    re.IGNORECASE,
)
_DEADLINE_RE = re.compile(
    r"\b(by (?:monday|tuesday|wednesday|thursday|friday|tomorrow|next week|eod|end of [a-z]+|\w+ \d{1,2}(?:, \d{4})?)|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:, \d{4})?)\b",
    re.IGNORECASE,
)


def compute_speaker_stats(segments: list[TranscriptSegment]) -> list[SpeakerStat]:
    turns: Counter[str] = Counter()
    words: Counter[str] = Counter()
    total_words = 0
    for seg in segments:
        wc = len(seg.text.split())
        turns[seg.speaker] += 1
        words[seg.speaker] += wc
        total_words += wc
    stats = [
        SpeakerStat(
            speaker=spk,
            turn_count=turns[spk],
            word_count=words[spk],
            share_pct=round((words[spk] / max(total_words, 1)) * 100.0, 1),
        )
        for spk in turns
    ]
    stats.sort(key=lambda s: s.word_count, reverse=True)
    return stats


def _heuristic_topics(segments: list[TranscriptSegment]) -> list[TopicSegment]:
    if not segments:
        return []
    n = len(segments)
    block_size = max(4, n // 4) if n > 8 else n
    topics: list[TopicSegment] = []
    for start in range(0, n, block_size):
        end = min(start + block_size - 1, n - 1)
        block = segments[start:end + 1]
        term_counts = Counter(
            tok for seg in block for tok in tokenize(seg.text) if len(tok) > 3
        )
        top_terms = [w for w, _ in term_counts.most_common(3)]
        label = ", ".join(top_terms).title() if top_terms else f"Segment {len(topics) + 1}"
        # Pick longest informative utterance as topic summary
        rep = max(block, key=lambda s: len(s.text))
        topics.append(TopicSegment(
            topic=label,
            start_turn=block[0].turn_index,
            end_turn=block[-1].turn_index,
            summary=rep.text[:220],
        ))
    return topics


def _heuristic_intelligence(segments: list[TranscriptSegment]) -> dict:
    actions: list[ActionItem] = []
    decisions: list[DecisionItem] = []
    open_questions: list[str] = []

    for i, seg in enumerate(segments):
        text = seg.text.strip()
        if not text:
            continue
        if _ACTION_PATTERNS.search(text) and len(text) > 18:
            dl_match = _DEADLINE_RE.search(text)
            priority = "high" if any(k in text.lower() for k in ("urgent", "asap", "critical", "blocker", "immediately")) else "medium"
            actions.append(ActionItem(
                owner=seg.speaker,
                action=text[:260],
                deadline=dl_match.group(0) if dl_match else None,
                priority=priority,
                evidence_turn=seg.turn_index,
            ))
        if _DECISION_PATTERNS.search(text) and len(text) > 18:
            decisions.append(DecisionItem(
                decision=text[:260],
                owner=seg.speaker,
                rationale=None,
                evidence_turn=seg.turn_index,
            ))
        if text.endswith("?") and len(text) > 15:
            # Consider open if no immediate conclusive reply
            next_text = segments[i + 1].text.lower() if i + 1 < len(segments) else ""
            if not any(w in next_text for w in ("yes", "no", "agreed", "sure", "definitely")):
                open_questions.append(f"[{seg.speaker}] {text}")

    # Extractive summary: pick top 4 information-dense turns across the meeting
    all_terms = Counter(tok for seg in segments for tok in tokenize(seg.text))
    scored: list[tuple[float, int, str]] = []
    for seg in segments:
        toks = tokenize(seg.text)
        if len(toks) < 4:
            continue
        score = sum(all_terms[t] for t in set(toks)) / (len(toks) ** 0.4)
        if _DECISION_PATTERNS.search(seg.text) or _ACTION_PATTERNS.search(seg.text):
            score *= 1.35
        scored.append((score, seg.turn_index, f"{seg.speaker}: {seg.text}"))
    scored.sort(key=lambda x: x[0], reverse=True)
    top_turns = sorted(scored[:4], key=lambda x: x[1])
    summary = " ".join(t[2] for t in top_turns) if top_turns else " ".join(s.text for s in segments[:3])

    return {
        "summary": summary[:1200],
        "topics": [t.model_dump() for t in _heuristic_topics(segments)],
        "action_items": [a.model_dump() for a in actions[:12]],
        "decisions": [d.model_dump() for d in decisions[:10]],
        "open_questions": open_questions[:8],
    }


class MeetingIntelligenceService:
    """Extracts structured meeting intelligence and indexes transcripts into the RAG store."""

    def __init__(self, sessions, llm: LLMService, enterprise: EnterpriseIngestionService):
        self.sessions = sessions
        self.llm = llm
        self.enterprise = enterprise

    def analyze_and_store(
        self,
        req: MeetingAnalyzeRequest,
        *,
        audio_filename: str | None = None,
        duration_seconds: float | None = None,
        stt_provider: str | None = None,
    ) -> MeetingOut:
        segments = req.segments or []
        if not segments and req.dialogue:
            segments = parse_dialogue_to_segments(req.dialogue)
        if not segments:
            raise AppError(422, "empty_transcript", "Provide either a dialogue string or transcript segments.")

        speakers = compute_speaker_stats(segments)
        transcript_lines = [
            f"[{seg.turn_index}] {seg.speaker}"
            + (f" ({seg.start_time:.1f}s-{seg.end_time:.1f}s)" if seg.start_time is not None and seg.end_time is not None else "")
            + f": {seg.text}"
            for seg in segments
        ]
        prompt_transcript = "\n".join(transcript_lines[:160])
        if self.llm.is_remote:
            parsed = self.llm.generate_json(
                _MEETING_SYSTEM_PROMPT,
                f"Meeting Title: {req.title}\n\nTranscript:\n{prompt_transcript}",
            )
            llm_used = self.llm.provider
        else:
            parsed = None
            llm_used = "deterministic_heuristic"
        if not parsed:
            parsed = _heuristic_intelligence(segments)
            if not self.llm.is_remote:
                llm_used = "deterministic_heuristic"

        summary = str(parsed.get("summary") or "").strip()
        topics = [TopicSegment.model_validate(t) for t in (parsed.get("topics") or []) if isinstance(t, dict) and t.get("topic")]
        action_items = [ActionItem.model_validate(a) for a in (parsed.get("action_items") or []) if isinstance(a, dict) and a.get("action")]
        decisions = [DecisionItem.model_validate(d) for d in (parsed.get("decisions") or []) if isinstance(d, dict) and d.get("decision")]
        open_questions = [str(q) for q in (parsed.get("open_questions") or []) if q]

        document_id: str | None = None
        if req.index_into_rag:
            intel_block = (
                f"Meeting Summary: {summary}\n"
                + ("Decisions:\n" + "\n".join(f"- {d.decision}" for d in decisions) + "\n" if decisions else "")
                + ("Action Items:\n" + "\n".join(f"- [{a.owner}] {a.action}" for a in action_items) + "\n" if action_items else "")
                + "\nTranscript:\n" + "\n".join(f"{s.speaker}: {s.text}" for s in segments)
            )
            ingest_res = self.enterprise.ingest_batch(
                req.organization_id,
                req.project_id,
                [
                    EnterpriseDocumentIn(
                        external_doc_id=req.external_meeting_id,
                        source_name=audio_filename or f"{req.title[:80]}.txt",
                        source_type=req.source_type,
                        knowledge_type="meeting_transcript",
                        title=req.title,
                        content=intel_block,
                        author=", ".join(s.speaker for s in speakers[:5]) or None,
                        metadata={
                            "action_items_count": len(action_items),
                            "decisions_count": len(decisions),
                            "duration_seconds": duration_seconds,
                        },
                    )
                ],
                auto_provision_scope=True,
            )
            if ingest_res.items:
                document_id = ingest_res.items[0].document_id
        else:
            self.enterprise.ensure_scope(req.organization_id, req.project_id)

        meeting_id = str(uuid4())
        record = MeetingRecord(
            id=meeting_id,
            organization_id=req.organization_id,
            project_id=req.project_id,
            document_id=document_id,
            external_meeting_id=req.external_meeting_id,
            title=req.title[:512],
            source_type=req.source_type,
            audio_filename=audio_filename,
            duration_seconds=duration_seconds,
            transcript_json=json.dumps([s.model_dump() for s in segments]),
            summary=summary,
            topics_json=json.dumps([t.model_dump() for t in topics]),
            action_items_json=json.dumps([a.model_dump() for a in action_items]),
            decisions_json=json.dumps([d.model_dump() for d in decisions]),
            open_questions_json=json.dumps(open_questions),
            speakers_json=json.dumps([s.model_dump() for s in speakers]),
        )
        with self.sessions.begin() as session:
            session.add(record)
            session.flush()
            created_at = record.created_at

        return MeetingOut(
            id=meeting_id,
            organization_id=req.organization_id,
            project_id=req.project_id,
            document_id=document_id,
            external_meeting_id=req.external_meeting_id,
            title=req.title,
            source_type=req.source_type,
            audio_filename=audio_filename,
            duration_seconds=duration_seconds,
            transcript=segments,
            summary=summary,
            topics=topics,
            action_items=action_items,
            decisions=decisions,
            open_questions=open_questions,
            speakers=speakers,
            stt_provider=stt_provider,
            llm_provider=llm_used,
            created_at=created_at,
        )

    def list_meetings(self, organization_id: str, project_id: str, limit: int = 50) -> list[MeetingOut]:
        with self.sessions() as session:
            rows = session.scalars(
                select(MeetingRecord)
                .where(
                    MeetingRecord.organization_id == organization_id,
                    MeetingRecord.project_id == project_id,
                )
                .order_by(MeetingRecord.created_at.desc())
                .limit(limit)
            ).all()
            return [self._to_schema(row) for row in rows]

    def get_meeting(self, organization_id: str, project_id: str, meeting_id: str) -> MeetingOut:
        with self.sessions() as session:
            row = session.scalar(
                select(MeetingRecord).where(
                    MeetingRecord.organization_id == organization_id,
                    MeetingRecord.project_id == project_id,
                    MeetingRecord.id == meeting_id,
                )
            )
            if row is None:
                raise AppError(404, "meeting_not_found", "Meeting not found in this project.")
            return self._to_schema(row)

    @staticmethod
    def _to_schema(row: MeetingRecord) -> MeetingOut:
        return MeetingOut(
            id=row.id,
            organization_id=row.organization_id,
            project_id=row.project_id,
            document_id=row.document_id,
            external_meeting_id=row.external_meeting_id,
            title=row.title,
            source_type=row.source_type,
            audio_filename=row.audio_filename,
            duration_seconds=row.duration_seconds,
            transcript=[TranscriptSegment.model_validate(x) for x in json.loads(row.transcript_json)],
            summary=row.summary,
            topics=[TopicSegment.model_validate(x) for x in json.loads(row.topics_json)],
            action_items=[ActionItem.model_validate(x) for x in json.loads(row.action_items_json)],
            decisions=[DecisionItem.model_validate(x) for x in json.loads(row.decisions_json)],
            open_questions=json.loads(row.open_questions_json),
            speakers=[SpeakerStat.model_validate(x) for x in json.loads(row.speakers_json)],
            created_at=row.created_at,
        )

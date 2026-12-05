from dataclasses import dataclass
import json
import logging
from pathlib import Path

import httpx

from app.schemas import TranscriptSegment

logger = logging.getLogger(__name__)

QMSUM_RAW_BASE = "https://raw.githubusercontent.com/Yale-LILY/QMSum/main/data/ALL/jsonl"


@dataclass
class QMSumQuery:
    meeting_id: str
    query_type: str  # "general" or "specific"
    query: str
    answer: str
    relevant_spans: list[tuple[int, int]]


@dataclass
class QMSumMeeting:
    meeting_id: str
    split: str
    segments: list[TranscriptSegment]
    topics: list[dict]
    queries: list[QMSumQuery]


def _parse_spans(raw_spans: list) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for pair in raw_spans or []:
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            try:
                spans.append((int(pair[0]), int(pair[1])))
            except (TypeError, ValueError):
                continue
    return spans


def load_qmsum_split(
    split: str = "test",
    *,
    limit: int | None = None,
    cache_dir: str | Path = "data/subsets",
) -> list[QMSumMeeting]:
    """Loads Yale-LILY/QMSum JSONL split from local cache or GitHub."""
    cache_path = Path(cache_dir) / f"qmsum_{split}.jsonl"
    if not cache_path.exists():
        url = f"{QMSUM_RAW_BASE}/{split}.jsonl"
        logger.info("Downloading QMSum %s split from %s", split, url)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            cache_path.write_text(resp.text, encoding="utf-8")

    meetings: list[QMSumMeeting] = []
    with cache_path.open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh):
            if not line.strip():
                continue
            if limit is not None and len(meetings) >= limit:
                break
            raw = json.loads(line)
            meeting_id = f"qmsum_{split}_{idx:03d}"
            segments = [
                TranscriptSegment(
                    turn_index=t_idx,
                    speaker=str(turn.get("speaker") or "Speaker"),
                    text=str(turn.get("content") or "").strip(),
                )
                for t_idx, turn in enumerate(raw.get("meeting_transcripts", []))
                if str(turn.get("content") or "").strip()
            ]
            queries: list[QMSumQuery] = []
            for gq in raw.get("general_query_list", []):
                queries.append(QMSumQuery(
                    meeting_id=meeting_id,
                    query_type="general",
                    query=str(gq.get("query") or ""),
                    answer=str(gq.get("answer") or ""),
                    relevant_spans=[],
                ))
            for sq in raw.get("specific_query_list", []):
                queries.append(QMSumQuery(
                    meeting_id=meeting_id,
                    query_type="specific",
                    query=str(sq.get("query") or ""),
                    answer=str(sq.get("answer") or ""),
                    relevant_spans=_parse_spans(sq.get("relevant_text_span", [])),
                ))
            meetings.append(QMSumMeeting(
                meeting_id=meeting_id,
                split=split,
                segments=segments,
                topics=raw.get("topic_list", []),
                queries=queries,
            ))
    return meetings

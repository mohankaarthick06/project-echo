from dataclasses import dataclass
import json
import logging
from pathlib import Path
import re

from app.schemas import TranscriptSegment

logger = logging.getLogger(__name__)

_TURN_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 _.-]{0,40}?)\s*:\s*(.+)$")


@dataclass
class AMIMeeting:
    meeting_id: str
    split: str
    dialogue: str
    summary: str
    segments: list[TranscriptSegment]


def parse_dialogue_to_segments(dialogue: str) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    lines = [line.strip() for line in dialogue.splitlines() if line.strip()]
    for idx, line in enumerate(lines):
        match = _TURN_RE.match(line)
        if match:
            speaker = match.group(1).strip()
            text = match.group(2).strip()
        else:
            speaker = "Speaker"
            text = line
        if text:
            segments.append(TranscriptSegment(
                turn_index=len(segments),
                speaker=speaker,
                start_time=round(len(segments) * 4.5, 2),
                end_time=round((len(segments) + 1) * 4.5, 2),
                text=text,
            ))
    return segments


def load_ami_meetings(
    split: str = "test",
    *,
    limit: int | None = None,
    cache_dir: str | Path = "data/subsets",
) -> list[AMIMeeting]:
    """Loads AMI Meeting Corpus from local cache or HuggingFace knkarthick/AMI."""
    cache_path = Path(cache_dir) / f"ami_{split}.jsonl"
    rows: list[dict] = []

    if cache_path.exists():
        with cache_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rows.append(json.loads(line))
    else:
        from datasets import load_dataset

        ds = load_dataset("knkarthick/AMI", split=split)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("w", encoding="utf-8") as fh:
            for row in ds:
                rec = {
                    "id": str(row.get("id") or ""),
                    "dialogue": str(row.get("dialogue") or ""),
                    "summary": str(row.get("summary") or ""),
                }
                rows.append(rec)
                fh.write(json.dumps(rec) + "\n")

    if limit is not None:
        rows = rows[:limit]

    meetings: list[AMIMeeting] = []
    for row in rows:
        dialogue = row.get("dialogue", "")
        meetings.append(AMIMeeting(
            meeting_id=row.get("id", f"ami_{len(meetings)}"),
            split=split,
            dialogue=dialogue,
            summary=row.get("summary", ""),
            segments=parse_dialogue_to_segments(dialogue),
        ))
    return meetings

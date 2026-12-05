from __future__ import annotations

import re
import uuid

from app.models import MemoryRecord


class ConflictDetectionService:
    def detect(self, memories: list[MemoryRecord]) -> list[dict]:
        decisions = [m for m in memories if m.memory_type == "decision"]
        conflicts = []
        grouped: dict[tuple[str, str], list[MemoryRecord]] = {}
        for memory in decisions:
            key = (memory.organization_id, memory.project_id)
            grouped.setdefault(key, []).append(memory)

        for (organization_id, project_id), group in grouped.items():
            for index, left in enumerate(group):
                for right in group[index + 1:]:
                    same = self._normalized(left.content) == self._normalized(right.content)
                    if same:
                        continue
                    if self._potential_contradiction(left.content, right.content):
                        conflicts.append({
                            "conflict_id": f"conflict_{uuid.uuid4().hex[:12]}",
                            "conflict_type": "potential_decision_conflict",
                            "status": "review_required",
                            "memory_ids": [left.memory_id, right.memory_id],
                            "explanation": "Two distinct decisions exist for the same project and require human review.",
                            "evidence": [
                                {
                                    "memory_id": left.memory_id,
                                    "document_id": left.source_document_id,
                                    "chunk_id": left.source_chunk_id,
                                    "content": left.content,
                                },
                                {
                                    "memory_id": right.memory_id,
                                    "document_id": right.source_document_id,
                                    "chunk_id": right.source_chunk_id,
                                    "content": right.content,
                                },
                            ],
                        })
        return conflicts

    @staticmethod
    def _normalized(value: str) -> str:
        return re.sub(r"\W+", " ", value.casefold()).strip()

    @staticmethod
    def _potential_contradiction(left: str, right: str) -> bool:
        left_lower = left.casefold()
        right_lower = right.casefold()
        if left_lower == right_lower:
            return False
        # Only report textually dissimilar decisions; never resolve them automatically.
        return len(left_lower) > 20 and len(right_lower) > 20

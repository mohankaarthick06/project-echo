from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MemoryRecord


class DecisionIntelligenceService:
    def __init__(self, db: Session):
        self.db = db

    def lookup(self, organization_id: str, memory_id: str) -> dict | None:
        decision = self.db.scalar(
            select(MemoryRecord)
            .where(
                MemoryRecord.organization_id == organization_id,
                MemoryRecord.memory_id == memory_id,
                MemoryRecord.memory_type == "decision",
            )
            .order_by(MemoryRecord.version.desc())
        )
        if not decision:
            return None

        related = list(self.db.scalars(
            select(MemoryRecord)
            .where(
                MemoryRecord.organization_id == organization_id,
                MemoryRecord.project_id == decision.project_id,
                MemoryRecord.memory_id != memory_id,
                MemoryRecord.memory_type.in_(["problem", "solution", "issue"]),
            )
            .order_by(MemoryRecord.timestamp.desc())
            .limit(20)
        ))
        return {
            "memory_id": decision.memory_id,
            "content": decision.content,
            "reasoning": decision.reasoning,
            "timestamp": decision.timestamp,
            "source_document_id": decision.source_document_id,
            "source_chunk_id": decision.source_chunk_id,
            "related_memory_ids": [item.memory_id for item in related],
        }

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MemoryEntity, MemoryRecord
from app.schemas.memory import MemoryOutput


class MemoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: MemoryOutput) -> MemoryRecord:
        record = MemoryRecord(
            memory_id=data.memory_id,
            organization_id=data.organization_id,
            project_id=data.project_id,
            memory_type=data.memory_type,
            content=data.content,
            timestamp=data.timestamp,
            confidence=data.confidence,
            source_document_id=data.source_document_id,
            source_chunk_id=data.source_chunk_id,
            page_number=data.page_number,
            source_name=data.source_name,
            reasoning=data.reasoning,
            version=data.version,
        )
        self.db.add(record)
        self.db.flush()
        for entity in data.entities:
            self.db.add(MemoryEntity(
                memory_id=record.id,
                entity_id=entity.entity_id,
                entity_type=entity.entity_type,
                name=entity.name,
                normalized_name=entity.normalized_name,
                confidence=entity.confidence,
            ))
        self.db.commit()
        self.db.refresh(record)
        return record

    def get(self, organization_id: str, memory_id: str) -> MemoryRecord | None:
        return self.db.scalar(
            select(MemoryRecord).where(
                MemoryRecord.organization_id == organization_id,
                MemoryRecord.memory_id == memory_id,
            ).order_by(MemoryRecord.version.desc())
        )

    def list(
        self,
        organization_id: str,
        project_id: str | None = None,
        memory_type: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> list[MemoryRecord]:
        stmt = select(MemoryRecord).where(MemoryRecord.organization_id == organization_id)
        if project_id:
            stmt = stmt.where(MemoryRecord.project_id == project_id)
        if memory_type:
            stmt = stmt.where(MemoryRecord.memory_type == memory_type)
        if start_date:
            stmt = stmt.where(MemoryRecord.timestamp >= start_date)
        if end_date:
            stmt = stmt.where(MemoryRecord.timestamp <= end_date)
        return list(self.db.scalars(stmt.order_by(MemoryRecord.timestamp.desc())))

    def history(self, organization_id: str, memory_id: str) -> list[MemoryRecord]:
        stmt = (
            select(MemoryRecord)
            .where(
                MemoryRecord.organization_id == organization_id,
                MemoryRecord.memory_id == memory_id,
            )
            .order_by(MemoryRecord.version.asc())
        )
        return list(self.db.scalars(stmt))


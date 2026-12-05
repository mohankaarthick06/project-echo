from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm.adaption_client import LLMConfigurationError
from app.models import ExtractionJob, MemoryRecord
from app.schemas.memory import (
    ExtractRequest,
    ExtractResponse,
    HistoryResponse,
    MemoryOutput,
    EntityOutput,
)
from app.services.memory_extraction import MemoryExtractionService
from app.services.memory_repository import MemoryRepository

router = APIRouter(prefix="/api/v1/memory", tags=["memory"])


def organization_header(x_organization_id: str | None = Header(default=None)) -> str:
    if not x_organization_id:
        raise HTTPException(status_code=400, detail="X-Organization-ID header is required")
    return x_organization_id


def to_output(record: MemoryRecord) -> MemoryOutput:
    entities = [
        EntityOutput(
            entity_id=entity.entity_id,
            entity_type=entity.entity_type,
            name=entity.name,
            normalized_name=entity.normalized_name,
            confidence=entity.confidence,
        )
        for entity in record.entities
    ]
    return MemoryOutput(
        memory_id=record.memory_id,
        organization_id=record.organization_id,
        project_id=record.project_id,
        memory_type=record.memory_type,
        content=record.content,
        timestamp=record.timestamp,
        confidence=record.confidence,
        source_document_id=record.source_document_id,
        source_chunk_id=record.source_chunk_id,
        page_number=record.page_number,
        source_name=record.source_name,
        reasoning=record.reasoning,
        version=record.version,
        is_superseded=record.is_superseded,
        superseded_by_id=record.superseded_by_id,
        entities=entities,
    )


@router.post("/extract", response_model=ExtractResponse)
def extract_memories(
    request: ExtractRequest,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> ExtractResponse:
    if organization_id != request.organization_id:
        raise HTTPException(status_code=403, detail="Organization mismatch")
    job = ExtractionJob(
        organization_id=organization_id,
        status="processing",
        chunks_requested=len(request.chunks),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    service = MemoryExtractionService()
    repository = MemoryRepository(db)
    created = []
    errors = []
    for chunk in request.chunks:
        if chunk.organization_id != organization_id:
            errors.append(f"Chunk {chunk.chunk_id} belongs to a different organization")
            continue
        try:
            for memory in service.extract_chunk(chunk):
                record = repository.create(memory)
                created.append(to_output(record))
        except LLMConfigurationError as exc:
            job.status = "failed"
            job.error = str(exc)
            db.commit()
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            errors.append(f"Chunk {chunk.chunk_id}: {exc}")

    job.status = "failed" if errors and not created else ("partial" if errors else "completed")
    job.memories_created = len(created)
    job.error = "; ".join(errors) if errors else None
    job.completed_at = datetime.utcnow()
    db.commit()
    return ExtractResponse(
        job_id=job.job_id,
        status=job.status,
        memories_created=len(created),
        memories=created,
        errors=errors,
    )


@router.get("", response_model=list[MemoryOutput])
def list_memories(
    project_id: str | None = None,
    memory_type: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> list[MemoryOutput]:
    records = MemoryRepository(db).list(
        organization_id=organization_id,
        project_id=project_id,
        memory_type=memory_type,
        start_date=start_date,
        end_date=end_date,
    )
    return [to_output(record) for record in records]


@router.get("/project/{project_id}", response_model=list[MemoryOutput])
def list_project_memories(
    project_id: str,
    memory_type: str | None = None,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> list[MemoryOutput]:
    records = MemoryRepository(db).list(
        organization_id=organization_id,
        project_id=project_id,
        memory_type=memory_type,
    )
    return [to_output(record) for record in records]


@router.get("/history/{memory_id}", response_model=HistoryResponse)
def memory_history(
    memory_id: str,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> HistoryResponse:
    records = MemoryRepository(db).history(organization_id, memory_id)
    if not records:
        raise HTTPException(status_code=404, detail="Memory not found")
    return HistoryResponse(memory_id=memory_id, versions=[to_output(record) for record in records])


@router.get("/{memory_id}", response_model=MemoryOutput)
def get_memory(
    memory_id: str,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> MemoryOutput:
    record = MemoryRepository(db).get(organization_id, memory_id)
    if not record:
        raise HTTPException(status_code=404, detail="Memory not found")
    return to_output(record)

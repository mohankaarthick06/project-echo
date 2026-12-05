from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MemoryRecord
from app.schemas.graph import ConflictOutput, DecisionLookup, GraphRelationship, RelationshipExtractionRequest
from app.services.conflict_detection import ConflictDetectionService
from app.services.decision_intelligence import DecisionIntelligenceService
from app.services.graph_service import GraphService
from app.services.relationship_extraction import RelationshipExtractionService

router = APIRouter(prefix="/api/v1", tags=["graph-intelligence"])
graph_service = GraphService()


def organization_header(x_organization_id: str | None = Header(default=None)) -> str:
    if not x_organization_id:
        raise HTTPException(status_code=400, detail="X-Organization-ID header is required")
    return x_organization_id


@router.post("/relationships/extract", response_model=list[GraphRelationship])
def extract_relationships(
    request: RelationshipExtractionRequest,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> list[GraphRelationship]:
    if request.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="Organization mismatch")
    stmt = select(MemoryRecord).where(
        MemoryRecord.organization_id == organization_id,
        MemoryRecord.project_id == request.project_id,
    )
    if request.memory_ids:
        stmt = stmt.where(MemoryRecord.memory_id.in_(request.memory_ids))
    memories = list(db.scalars(stmt))
    relationship_records = RelationshipExtractionService(graph_service).extract_for_memories(memories, organization_id)
    return [
        GraphRelationship(
            relationship_id=item["relationship_id"],
            relationship_type=item["relationship_type"],
            source_type=item["source_type"],
            source_id=item["source_id"],
            target_type=item["target_type"],
            target_id=item["target_id"],
            confidence=item["confidence"],
            source_document_id=item["source_document_id"],
            source_chunk_id=item["source_chunk_id"],
            evidence=item["evidence"],
        )
        for item in relationship_records
    ]


@router.get("/graph/relationships", response_model=list[GraphRelationship])
def list_relationships(
    organization_id: str = Depends(organization_header),
) -> list[GraphRelationship]:
    return [
        GraphRelationship(
            relationship_id=item["relationship_id"],
            relationship_type=item["relationship_type"],
            source_type=item["source_type"],
            source_id=item["source_id"],
            target_type=item["target_type"],
            target_id=item["target_id"],
            confidence=item["confidence"],
            source_document_id=item["source_document_id"],
            source_chunk_id=item["source_chunk_id"],
            evidence=item["evidence"],
        )
        for item in graph_service.list_relationships(organization_id)
    ]


@router.get("/conflicts", response_model=list[ConflictOutput])
def get_conflicts(
    project_id: str | None = None,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> list[ConflictOutput]:
    stmt = select(MemoryRecord).where(
        MemoryRecord.organization_id == organization_id
    )
    if project_id:
        stmt = stmt.where(MemoryRecord.project_id == project_id)
    memories = list(db.scalars(stmt))
    return [ConflictOutput.model_validate(item) for item in ConflictDetectionService().detect(memories)]


@router.get("/decisions/{memory_id}", response_model=DecisionLookup)
def decision_lookup(
    memory_id: str,
    organization_id: str = Depends(organization_header),
    db: Session = Depends(get_db),
) -> DecisionLookup:
    result = DecisionIntelligenceService(db).lookup(organization_id, memory_id)
    if not result:
        raise HTTPException(status_code=404, detail="Decision not found")
    return DecisionLookup.model_validate(result)

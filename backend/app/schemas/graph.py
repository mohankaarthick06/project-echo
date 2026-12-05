from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class GraphRelationship(BaseModel):
    relationship_id: str
    relationship_type: str
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    confidence: float = Field(ge=0.0, le=1.0)
    source_document_id: str
    source_chunk_id: str
    evidence: str


class RelationshipExtractionRequest(BaseModel):
    organization_id: str
    project_id: str
    memory_ids: list[str] = []


class ConflictOutput(BaseModel):
    conflict_id: str
    conflict_type: str
    status: Literal["review_required"]
    memory_ids: list[str]
    explanation: str
    evidence: list[dict]


class DecisionLookup(BaseModel):
    memory_id: str
    content: str
    reasoning: str | None
    timestamp: datetime
    source_document_id: str
    source_chunk_id: str
    related_memory_ids: list[str] = []

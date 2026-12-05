from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


MemoryType = Literal[
    "decision", "discussion", "event", "project_update",
    "problem", "solution", "action_item", "lesson_learned",
]


class ChunkInput(BaseModel):
    chunk_id: str
    document_id: str
    organization_id: str
    project_id: str
    content: str
    page_number: int | None = None
    source_name: str | None = None
    timestamp: datetime | None = None
    knowledge_type: str | None = None


class ExtractRequest(BaseModel):
    chunks: list[ChunkInput] = Field(min_length=1)
    organization_id: str


class EntityOutput(BaseModel):
    entity_id: str
    entity_type: Literal[
        "person", "team", "organization", "project", "technology",
        "product", "decision", "event", "issue",
    ]
    name: str
    normalized_name: str
    confidence: float = Field(ge=0.0, le=1.0)


class MemoryOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    memory_id: str
    organization_id: str
    project_id: str
    memory_type: MemoryType
    content: str
    timestamp: datetime
    confidence: float = Field(ge=0.0, le=1.0)
    source_document_id: str
    source_chunk_id: str
    page_number: int | None = None
    source_name: str | None = None
    reasoning: str | None = None
    version: int = 1
    is_superseded: bool = False
    superseded_by_id: str | None = None
    entities: list[EntityOutput] = []


class ExtractResponse(BaseModel):
    job_id: str
    status: Literal["completed", "partial", "failed"]
    memories_created: int
    memories: list[MemoryOutput]
    errors: list[str] = []


class HistoryResponse(BaseModel):
    memory_id: str
    versions: list[MemoryOutput]

import re
import uuid

from app.models import MemoryRecord
from app.services.graph_service import GraphService


class RelationshipExtractionService:
    ALLOWED = {
        "BELONGS_TO",
        "WORKED_ON",
        "MADE",
        "DISCUSSED",
        "CAUSED",
        "RESOLVED_BY",
        "RELATED_TO",
        "SUPERSEDES",
    }

    def __init__(self, graph: GraphService):
        self.graph = graph

    def extract_for_memories(
        self,
        memories: list[MemoryRecord],
        organization_id: str,
    ) -> list[dict]:
        relationships = []
        for memory in memories:
            memory_id = f"memory:{memory.memory_id}"
            self.graph.upsert_node(
                memory_id,
                "memory",
                {"memory_id": memory.memory_id, "organization_id": organization_id},
            )
            project_id = f"project:{memory.organization_id}:{memory.project_id}"
            self.graph.upsert_node(project_id, "project", {"project_id": memory.project_id})
            relationships.append(self.graph.create_relationship(
                "RELATED_TO",
                "memory",
                memory_id,
                "project",
                project_id,
                1.0,
                memory.source_document_id,
                memory.source_chunk_id,
                memory.content,
                organization_id,
            ))

            lowered = memory.content.lower()
            for entity in memory.entities:
                entity_id = f"entity:{entity.entity_type}:{entity.normalized_name}"
                self.graph.upsert_node(
                    entity_id,
                    entity.entity_type,
                    {"name": entity.name, "normalized_name": entity.normalized_name},
                )
                relationship_type = "MADE" if memory.memory_type == "decision" and entity.entity_type == "person" else "RELATED_TO"
                relationships.append(self.graph.create_relationship(
                    relationship_type,
                    "memory",
                    memory_id,
                    entity.entity_type,
                    entity_id,
                    entity.confidence,
                    memory.source_document_id,
                    memory.source_chunk_id,
                    memory.content,
                    organization_id,
                ))

            if memory.memory_type == "solution":
                issue_id = f"issue:{memory.organization_id}:{memory.project_id}"
                self.graph.upsert_node(issue_id, "issue", {"project_id": memory.project_id})
                relationships.append(self.graph.create_relationship(
                    "RESOLVED_BY",
                    "issue",
                    issue_id,
                    "solution",
                    memory_id,
                    memory.confidence,
                    memory.source_document_id,
                    memory.source_chunk_id,
                    memory.content,
                    organization_id,
                ))
        return relationships

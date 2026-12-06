from __future__ import annotations

import json
import uuid
from threading import Lock
from typing import Any

from app.config import get_settings

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None


class GraphService:
    NODE_LABELS = {
        "organization": "Organization",
        "project": "Project",
        "person": "Person",
        "team": "Team",
        "technology": "Technology",
        "product": "Product",
        "decision": "Decision",
        "event": "Event",
        "issue": "Issue",
        "solution": "Solution",
        "memory": "Memory",
    }

    def __init__(self) -> None:
        settings = get_settings()
        self._driver = None
        self._fallback_nodes: dict[str, dict[str, Any]] = {}
        self._fallback_relationships: dict[str, dict[str, Any]] = {}
        self._relationship_lock = Lock()
        if settings.neo4j_password and GraphDatabase:
            self._driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.resolved_neo4j_username, settings.neo4j_password),
            )
            self._create_constraints()

    def close(self) -> None:
        if self._driver:
            self._driver.close()

    def _create_constraints(self) -> None:
        statements = [
            "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.entity_id IS UNIQUE",
            "CREATE CONSTRAINT memory_id IF NOT EXISTS FOR (n:Memory) REQUIRE n.memory_id IS UNIQUE",
        ]
        with self._driver.session() as session:
            for statement in statements:
                session.run(statement)

    def upsert_node(
        self,
        entity_id: str,
        entity_type: str,
        properties: dict[str, Any],
    ) -> None:
        label = self.NODE_LABELS.get(entity_type, "Entity")
        record = {"entity_id": entity_id, "entity_type": entity_type, **properties}
        if not self._driver:
            self._fallback_nodes[entity_id] = record
            return
        query = (
            f"MERGE (n:{label}:Entity {{entity_id: $entity_id}}) "
            "SET n += $properties"
        )
        with self._driver.session() as session:
            session.run(query, entity_id=entity_id, properties=record)

    def create_relationship(
        self,
        relationship_type: str,
        source_type: str,
        source_id: str,
        target_type: str,
        target_id: str,
        confidence: float,
        source_document_id: str,
        source_chunk_id: str,
        evidence: str,
        organization_id: str,
    ) -> dict[str, Any]:
        relationship_type = relationship_type.upper().replace(" ", "_")
        identity = json.dumps([organization_id, relationship_type, source_id, target_id])
        relationship_id = f"rel_{uuid.uuid5(uuid.NAMESPACE_URL, identity).hex}"
        relationship = {
            "relationship_id": relationship_id,
            "relationship_type": relationship_type,
            "source_type": source_type,
            "source_id": source_id,
            "target_type": target_type,
            "target_id": target_id,
            "confidence": confidence,
            "source_document_id": source_document_id,
            "source_chunk_id": source_chunk_id,
            "evidence": evidence,
            "organization_id": organization_id,
        }
        if not self._driver:
            with self._relationship_lock:
                self._fallback_relationships[relationship_id] = relationship
            return relationship

        query = (
            "MATCH (source:Entity {entity_id: $source_id}) "
            "MATCH (target:Entity {entity_id: $target_id}) "
            f"MERGE (source)-[r:{relationship_type}]->(target) "
            "SET r += $properties"
        )
        with self._driver.session() as session:
            session.run(query, source_id=source_id, target_id=target_id, properties=relationship)
        return relationship

    def list_relationships(self, organization_id: str) -> list[dict[str, Any]]:
        if not self._driver:
            with self._relationship_lock:
                return [
                    item for item in self._fallback_relationships.values()
                    if item["organization_id"] == organization_id
                ]
        query = (
            "MATCH (source)-[r]->(target) "
            "WHERE r.organization_id = $organization_id "
            "RETURN r, source.entity_id AS source_id, target.entity_id AS target_id"
        )
        with self._driver.session() as session:
            rows = session.run(query, organization_id=organization_id)
            return [dict(row["r"]) for row in rows]


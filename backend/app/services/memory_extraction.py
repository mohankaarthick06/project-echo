"""Organizational memory extraction powered by centralized Adaption LLM service."""

import json
import re
import uuid
from datetime import datetime, timezone

from langchain_core.prompts import ChatPromptTemplate

from app.config import get_settings
from app.llm.service import LLMService, get_llm_service
from app.schemas.memory import ChunkInput, EntityOutput, MemoryOutput

MEMORY_PATTERNS = (
    ("decision", (r"\bdecided\b", r"\bselected\b", r"\bagreed\b", r"\bapproved\b")),
    ("discussion", (r"\bdiscussed\b", r"\bdebated\b", r"\bmeeting\b")),
    ("event", (r"\blaunched\b", r"\brelease\b", r"\bmilestone\b", r"\boccurred\b")),
    ("project_update", (r"\bstatus\b", r"\bprogress\b", r"\bcompleted\b", r"\bdue\b")),
    ("problem", (r"\bissue\b", r"\bproblem\b", r"\bfailing\b", r"\bbug\b", r"\berror\b")),
    ("solution", (r"\bresolved\b", r"\bfixed\b", r"\bsolution\b", r"\bmitigation\b")),
    ("action_item", (r"\baction item\b", r"\bfollow up\b", r"\bowner\b", r"\btodo\b")),
    ("lesson_learned", (r"\blesson learned\b", r"\bretrospective\b", r"\bshould have\b")),
)

ENTITY_PATTERNS = (
    ("person", r"\b[A-Z][a-z]+ [A-Z][a-z]+\b"),
    (
        "technology",
        r"\b(PostgreSQL|Neo4j|Python|FastAPI|LangChain|Adaption|Qdrant|Docker|React|Kafka)\b",
    ),
)

_EXTRACTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Extract only organizational knowledge explicitly supported by the source text. "
            "Return ONLY a JSON array of objects with keys: memory_type, content, "
            "timestamp, confidence, reasoning, entities. memory_type must be one of: "
            "decision, discussion, event, project_update, problem, solution, action_item, "
            "lesson_learned. entities is an array of {{entity_type, name}}. Do not infer unstated facts.",
        ),
        ("human", "Source:\n{source_text}"),
    ]
)


class MemoryValidationService:
    def validate(self, data: MemoryOutput) -> MemoryOutput:
        if not data.content.strip():
            raise ValueError("Memory content cannot be empty")
        if not data.source_document_id or not data.source_chunk_id:
            raise ValueError("Memory provenance is required")
        return data


class EntityExtractionService:
    def extract(self, chunk: ChunkInput) -> list[EntityOutput]:
        entities: dict[tuple[str, str], EntityOutput] = {}
        for entity_type, pattern in ENTITY_PATTERNS:
            for match in re.finditer(pattern, chunk.content):
                name = match.group(1) if match.lastindex else match.group(0)
                normalized = re.sub(r"\W+", "_", name.lower()).strip("_")
                key = (entity_type, normalized)
                if key not in entities:
                    entities[key] = EntityOutput(
                        entity_id=f"entity_{normalized}",
                        entity_type=entity_type,
                        name=name,
                        normalized_name=normalized,
                        confidence=0.82,
                    )
        return list(entities.values())


class MemoryExtractionService:
    """Extracts structured memory records via centralized Adaption LLM or deterministic rules."""

    def __init__(self, llm_service: LLMService | None = None) -> None:
        self.settings = get_settings()
        self._llm = llm_service
        self.validator = MemoryValidationService()
        self.entity_extractor = EntityExtractionService()

    def extract_chunk(self, chunk: ChunkInput) -> list[MemoryOutput]:
        if not self.settings.mock_extraction:
            return self._extract_with_adaption(chunk)
        return self._extract_heuristic(chunk)

    def _extract_heuristic(self, chunk: ChunkInput) -> list[MemoryOutput]:
        matches = []
        lowered = chunk.content.lower()
        for memory_type, patterns in MEMORY_PATTERNS:
            if any(re.search(pattern, lowered) for pattern in patterns):
                matches.append(memory_type)
        if not matches:
            matches = ["discussion"]

        output = []
        for memory_type in matches:
            entities = self.entity_extractor.extract(chunk)
            output.append(
                MemoryOutput(
                    memory_id=f"memory_{uuid.uuid4().hex[:12]}",
                    organization_id=chunk.organization_id,
                    project_id=chunk.project_id,
                    memory_type=memory_type,
                    content=chunk.content.strip(),
                    timestamp=chunk.timestamp or datetime.now(timezone.utc),
                    confidence=0.78,
                    source_document_id=chunk.document_id,
                    source_chunk_id=chunk.chunk_id,
                    page_number=chunk.page_number,
                    source_name=chunk.source_name,
                    reasoning=None,
                    entities=entities,
                )
            )
        return [self.validator.validate(item) for item in output]

    def _extract_with_adaption(self, chunk: ChunkInput) -> list[MemoryOutput]:
        llm = self._llm or get_llm_service(self.settings)
        raw = llm.invoke_prompt(
            _EXTRACTION_PROMPT,
            {"source_text": chunk.content},
            temperature=0.0,
        )
        cleaned = raw.strip()
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
        if fence_match:
            cleaned = fence_match.group(1).strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, list):
            raise ValueError("Adaption extraction response must be a JSON array")

        output = []
        for item in parsed:
            entities = []
            for entity in item.get("entities", []):
                name = str(entity.get("name", "")).strip()
                if not name:
                    continue
                entity_type = entity.get("entity_type")
                if entity_type not in {
                    "person",
                    "team",
                    "organization",
                    "project",
                    "technology",
                    "product",
                    "decision",
                    "event",
                    "issue",
                }:
                    continue
                normalized = re.sub(r"\W+", "_", name.lower()).strip("_")
                entities.append(
                    EntityOutput(
                        entity_id=f"entity_{normalized}",
                        entity_type=entity_type,
                        name=name,
                        normalized_name=normalized,
                        confidence=float(item.get("confidence", 0.75)),
                    )
                )
            timestamp = item.get("timestamp")
            try:
                parsed_timestamp = (
                    datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                    if timestamp
                    else None
                )
            except (AttributeError, ValueError):
                parsed_timestamp = None
            output.append(
                MemoryOutput(
                    memory_id=f"memory_{uuid.uuid4().hex[:12]}",
                    organization_id=chunk.organization_id,
                    project_id=chunk.project_id,
                    memory_type=item["memory_type"],
                    content=item["content"].strip(),
                    timestamp=parsed_timestamp or chunk.timestamp or datetime.now(timezone.utc),
                    confidence=float(item.get("confidence", 0.75)),
                    source_document_id=chunk.document_id,
                    source_chunk_id=chunk.chunk_id,
                    page_number=chunk.page_number,
                    source_name=chunk.source_name,
                    reasoning=item.get("reasoning"),
                    entities=entities,
                )
            )
        return [self.validator.validate(item) for item in output]

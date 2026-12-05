"""Organization- and project-isolated conversation management."""

from __future__ import annotations

from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

from app.schemas.rag import Citation, ConversationResponse, ConversationTurn


class ConversationNotFoundError(LookupError):
    """Raised when a conversation ID does not exist."""


class ConversationAccessError(PermissionError):
    """Raised when a conversation belongs to a different organization or project."""


class InMemoryConversationStore:
    """Thread-safe conversation history store enforcing strict org/project isolation."""

    def __init__(self) -> None:
        self._conversations: dict[str, ConversationResponse] = {}
        self._lock = RLock()

    def create(
        self,
        organization_id: str,
        project_id: str,
        title: str | None = None,
        conversation_id: str | None = None,
    ) -> ConversationResponse:
        """Create and persist a new conversation scoped to org and project."""
        if not organization_id or not project_id:
            raise ValueError("organization_id and project_id are required.")
        conv_id = conversation_id or f"conv_{uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)
        record = ConversationResponse(
            conversation_id=conv_id,
            organization_id=organization_id,
            project_id=project_id,
            title=title,
            turns=[],
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._conversations[conv_id] = record
        return record.model_copy(deep=True)

    def get(
        self,
        conversation_id: str,
        organization_id: str,
        project_id: str,
    ) -> ConversationResponse:
        """Fetch a conversation only if it belongs to the caller's org and project."""
        with self._lock:
            record = self._conversations.get(conversation_id)
            if record is None:
                raise ConversationNotFoundError(
                    f"Conversation '{conversation_id}' not found."
                )
            if (
                record.organization_id != organization_id
                or record.project_id != project_id
            ):
                raise ConversationAccessError(
                    "Access denied: conversation belongs to a different organization or project."
                )
            return record.model_copy(deep=True)

    def get_or_create(
        self,
        conversation_id: str | None,
        organization_id: str,
        project_id: str,
    ) -> ConversationResponse:
        """Return an existing verified conversation or create a new one."""
        if conversation_id:
            try:
                return self.get(
                    conversation_id=conversation_id,
                    organization_id=organization_id,
                    project_id=project_id,
                )
            except ConversationNotFoundError:
                return self.create(
                    organization_id=organization_id,
                    project_id=project_id,
                    conversation_id=conversation_id,
                )
        return self.create(organization_id=organization_id, project_id=project_id)

    def append_turn(
        self,
        conversation_id: str,
        organization_id: str,
        project_id: str,
        role: str,
        content: str,
        citations: list[Citation] | None = None,
        document_ids: list[str] | None = None,
    ) -> ConversationResponse:
        """Append a turn after verifying organization and project ownership."""
        with self._lock:
            record = self._conversations.get(conversation_id)
            if record is None:
                raise ConversationNotFoundError(
                    f"Conversation '{conversation_id}' not found."
                )
            if (
                record.organization_id != organization_id
                or record.project_id != project_id
            ):
                raise ConversationAccessError(
                    "Access denied: cannot write to another organization or project's conversation."
                )
            turn = ConversationTurn(
                role=role,  # type: ignore[arg-type]
                content=content,
                citations=list(citations or []),
                document_ids=list(document_ids or []),
                timestamp=datetime.now(timezone.utc),
            )
            record.turns.append(turn)
            record.updated_at = datetime.now(timezone.utc)
            return record.model_copy(deep=True)

"""Internal notification records and explicit process-local fixture storage."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from threading import Lock
from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field

from .schemas import NonBlankText, NormalizedScore, Recommendation, RecommendationKind, Scope, SourceCitation, SourceIdentifier


def _digest(value: tuple) -> str:
    return sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def _evidence_keys(citations: tuple[SourceCitation, ...]) -> frozenset[tuple[str, str, str, str]]:
    return frozenset((c.scope.organization_id, c.scope.project_id, c.document_id, c.chunk_id) for c in citations)


class Notification(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    event_id: str
    scope: Scope
    recipient_id: SourceIdentifier
    recommendation_ref: str
    historical_issue: NonBlankText
    citations: Annotated[tuple[SourceCitation, ...], Field(min_length=1)]
    explanation: NonBlankText
    documented_solution: SourceIdentifier | None
    relevance_score: NormalizedScore
    created_at: datetime
    read: bool = False
    kind: RecommendationKind = "historical_incident"

    def evidence_keys(self) -> frozenset[tuple[str, str, str, str]]:
        return _evidence_keys(self.citations)

    @classmethod
    def from_recommendation(
        cls, *, event_id: str, scope: Scope, recipient_id: str, recommendation: Recommendation,
    ) -> "Notification":
        evidence = tuple(sorted(_evidence_keys(recommendation.citations)))
        reference = _digest(evidence)
        return cls(
            id=_digest((scope.organization_id, scope.project_id, event_id, recipient_id, reference)),
            event_id=event_id,
            scope=scope,
            recipient_id=recipient_id,
            recommendation_ref=reference,
            historical_issue=recommendation.historical_issue,
            citations=recommendation.citations,
            explanation=recommendation.explanation,
            documented_solution=recommendation.documented_solution,
            relevance_score=recommendation.relevance_score,
            created_at=datetime.now(UTC),
            kind=recommendation.kind,
        )


class InsertOutcome(StrEnum):
    CREATED = "created"
    DUPLICATE = "duplicate"
    EVENT_LIMIT = "event_limit"


class NotificationStore(Protocol):
    def insert(self, notification: Notification, *, event_limit: int) -> InsertOutcome:
        """Atomically enforce evidence uniqueness and the quota for this recipient and event."""
        ...

    def list_for_recipient(
        self, scope: Scope, recipient_id: str, *, after: str | None = None, limit: int | None = None,
    ) -> Sequence[Notification]: ...

    def get_for_recipient(self, scope: Scope, recipient_id: str, notification_id: str) -> Notification | None: ...

    def mark_read(self, scope: Scope, recipient_id: str, notification_id: str) -> Notification | None: ...


class InMemoryNotificationStore:
    """Fixture store with atomic writes across threads sharing one instance."""

    def __init__(self):
        self._records: dict[tuple[Scope, str], dict[str, Notification]] = {}
        self._events: dict[tuple[Scope, str, str], set[str]] = {}
        self._lock = Lock()

    def insert(self, notification: Notification, *, event_limit: int) -> InsertOutcome:
        recipient = notification.scope, notification.recipient_id
        event = (*recipient, notification.event_id)
        evidence = notification.evidence_keys()
        with self._lock:
            records = self._records.setdefault(recipient, {})
            existing_ids = self._events.setdefault(event, set())
            if any(evidence & records[id_].evidence_keys() for id_ in existing_ids):
                return InsertOutcome.DUPLICATE
            if len(existing_ids) >= event_limit:
                return InsertOutcome.EVENT_LIMIT
            records[notification.id] = notification
            existing_ids.add(notification.id)
        return InsertOutcome.CREATED

    def list_for_recipient(
        self, scope: Scope, recipient_id: str, *, after: str | None = None, limit: int | None = None,
    ) -> Sequence[Notification]:
        with self._lock:
            records = self._records.get((scope, recipient_id), {})
            if after is None and limit is None:
                return tuple(records.values())
            ids = [identifier for identifier in sorted(records) if after is None or identifier > after]
            return tuple(records[identifier] for identifier in ids[:limit])

    def get_for_recipient(self, scope: Scope, recipient_id: str, notification_id: str) -> Notification | None:
        with self._lock:
            return self._records.get((scope, recipient_id), {}).get(notification_id)

    def mark_read(self, scope: Scope, recipient_id: str, notification_id: str) -> Notification | None:
        with self._lock:
            records = self._records.get((scope, recipient_id), {})
            notification = records.get(notification_id)
            if notification is None:
                return None
            if not notification.read:
                notification = notification.model_copy(update={"read": True})
                records[notification_id] = notification
            return notification

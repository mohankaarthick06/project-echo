"""Provisional activity input and proactive discovery entry point.

The application hook calls ``process(event, access)`` after the primary activity
commits. Build the event from the persisted activity, and derive the recipient
from its authenticated actor. Replay the same event ID and content when retrying
a retryable result. A retry fetches evidence again under current permissions.
Keep discovery failures separate from the success of the primary activity.

The store must atomically enforce the per-recipient event quota and evidence
uniqueness and scope all reads and updates by recipient and project. The fixture
store is process-local and loses its state on restart. The real integration
needs durable storage and canonical document/chunk resolution with current
source permissions before notification content is returned. If the real system
has document-level access rules, apply them alongside the project grants.
"""

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .notifications import InMemoryNotificationStore, InsertOutcome, Notification, NotificationStore
from .providers import topic_terms
from .schemas import AccessContext, CurrentIssue, NormalizedScore, Scope
from .service import DiscoveryAccessDenied, DiscoveryService, DiscoveryUnavailable


MAX_ACTIVITY_LENGTH = 8_000
SUPPORTED_ACTIVITY_TYPES = frozenset({"issue_submitted", "project_update_recorded", "discussion_recorded"})
EventId = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")]
EventType = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")]


class ActivityEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    event_id: EventId
    event_type: EventType
    scope: Scope
    content: str = Field(max_length=MAX_ACTIVITY_LENGTH)
    occurred_at: datetime | None = None


class ProactiveConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    min_relevance: NormalizedScore = 0.70
    max_notifications: int = Field(default=3, ge=1, le=10, strict=True)


class ProcessingResult(BaseModel):
    status: Literal[
        "processed", "no_match", "not_eligible", "unsupported_event", "invalid_event", "insufficient_content",
        "unauthorized", "invalid_evidence", "retryable_failure",
    ]
    event_id: str | None = None
    created_ids: tuple[str, ...] = ()
    duplicate_count: int = 0
    limit_reached: bool = False
    unavailable_enrichments: tuple[str, ...] = ()
    error_code: Literal[
        "authorization_unavailable", "discovery_unavailable", "retrieval_unavailable", "source_unavailable",
        "notification_storage_unavailable",
    ] | None = None


class NotificationStorageUnavailable(RuntimeError):
    """A notification store operation could not be completed."""


class ProactiveDiscovery:
    def __init__(
        self, discovery: DiscoveryService, store: NotificationStore, *, config: ProactiveConfig = ProactiveConfig(),
        verify_sources: Callable[[AccessContext, Notification], bool] | None = None,
    ):
        if discovery.mode == "real" and isinstance(store, InMemoryNotificationStore):
            raise NotificationStorageUnavailable("Real discovery requires a non-fixture notification store.")
        if discovery.mode == "real" and verify_sources is None:
            raise DiscoveryUnavailable("Real notifications require canonical source revalidation.", code="source_unavailable")
        self.discovery = discovery
        self.store = store
        self.config = config
        self.verify_sources = verify_sources

    def process(self, payload: ActivityEvent | Mapping[str, object], access: AccessContext) -> ProcessingResult:
        try:
            event = ActivityEvent.model_validate(payload)
        except ValidationError:
            return ProcessingResult(status="invalid_event")

        error_code: Literal["authorization_unavailable", "discovery_unavailable"] = "authorization_unavailable"
        try:
            self.discovery.authorized_scopes(event.scope, access)
            if event.event_type not in SUPPORTED_ACTIVITY_TYPES:
                return ProcessingResult(status="unsupported_event", event_id=event.event_id)
            if len(topic_terms(event.content)) < 2:
                return ProcessingResult(status="insufficient_content", event_id=event.event_id)

            error_code = "discovery_unavailable"
            result = self.discovery.discover(CurrentIssue(scope=event.scope, text=event.content), access)
            if not result.recommendations:
                status = "invalid_evidence" if result.rejected_evidence else "no_match"
                return ProcessingResult(status=status, event_id=event.event_id, unavailable_enrichments=result.unavailable_enrichments)

            error_code = "authorization_unavailable"
            scopes = self.discovery.authorized_scopes(event.scope, access)
        except DiscoveryAccessDenied:
            return ProcessingResult(status="unauthorized", event_id=event.event_id)
        except DiscoveryUnavailable as exc:
            code = exc.code if exc.code in ("source_unavailable", "retrieval_unavailable", "authorization_unavailable") else error_code
            return ProcessingResult(status="retryable_failure", event_id=event.event_id, error_code=code)

        created_ids: list[str] = []
        duplicate_count = 0
        for recommendation in result.recommendations:
            if (
                recommendation.relevance_score < self.config.min_relevance
                or recommendation.scope not in scopes
                or not recommendation.citations
                or any(citation.scope != recommendation.scope for citation in recommendation.citations)
            ):
                continue
            notification = Notification.from_recommendation(
                event_id=event.event_id, scope=event.scope, recipient_id=access.principal_id, recommendation=recommendation,
            )
            try:
                if not self._visible(notification, event.scope, access, scopes):
                    continue
            except Exception:
                return ProcessingResult(
                    status="retryable_failure", event_id=event.event_id, created_ids=tuple(created_ids),
                    duplicate_count=duplicate_count, error_code="source_unavailable",
                )
            try:
                outcome = self.store.insert(notification, event_limit=self.config.max_notifications)
                if not isinstance(outcome, InsertOutcome):
                    raise NotificationStorageUnavailable("Invalid notification insert outcome.")
            except Exception:
                return ProcessingResult(
                    status="retryable_failure", event_id=event.event_id, created_ids=tuple(created_ids),
                    duplicate_count=duplicate_count, error_code="notification_storage_unavailable",
                )
            if outcome is InsertOutcome.CREATED:
                created_ids.append(notification.id)
            elif outcome is InsertOutcome.DUPLICATE:
                duplicate_count += 1
            else:
                return ProcessingResult(
                    status="processed", event_id=event.event_id, created_ids=tuple(created_ids),
                    duplicate_count=duplicate_count, limit_reached=True, unavailable_enrichments=result.unavailable_enrichments,
                )

        return ProcessingResult(
            status="processed" if created_ids or duplicate_count else "not_eligible",
            event_id=event.event_id, created_ids=tuple(created_ids), duplicate_count=duplicate_count,
            unavailable_enrichments=result.unavailable_enrichments,
        )

    def list_notifications(self, scope: Scope, access: AccessContext) -> tuple[Notification, ...]:
        scopes = self.discovery.authorized_scopes(scope, access)
        try:
            return tuple(
                item for item in self.store.list_for_recipient(scope, access.principal_id)
                if self._visible(item, scope, access, scopes)
            )
        except DiscoveryUnavailable:
            raise
        except Exception as exc:
            raise NotificationStorageUnavailable("Could not list notifications.") from exc

    def notification_page(
        self, scope: Scope, access: AccessContext, *, limit: int, after: str | None,
    ) -> tuple[tuple[Notification, ...], str | None]:
        if not 1 <= limit <= 50:
            raise ValueError("Notification limit must be between 1 and 50.")
        scopes = self.discovery.authorized_scopes(scope, access)
        visible: list[Notification] = []
        cursor = after
        try:
            while True:
                batch = self.store.list_for_recipient(scope, access.principal_id, after=cursor, limit=limit + 1)
                for item in batch:
                    if cursor is not None and item.id <= cursor:
                        raise NotificationStorageUnavailable("Notification page did not advance.")
                    cursor = item.id
                    if self._visible(item, scope, access, scopes):
                        visible.append(item)
                        if len(visible) > limit:
                            return tuple(visible[:limit]), visible[limit - 1].id
                if len(batch) < limit + 1:
                    return tuple(visible), None
        except DiscoveryUnavailable:
            raise
        except Exception as exc:
            raise NotificationStorageUnavailable("Could not list notifications.") from exc

    def get_notification(self, scope: Scope, access: AccessContext, notification_id: str) -> Notification | None:
        scopes = self.discovery.authorized_scopes(scope, access)
        try:
            item = self.store.get_for_recipient(scope, access.principal_id, notification_id)
            if item is not None and item.id == notification_id and self._visible(item, scope, access, scopes):
                return item
            return None
        except DiscoveryUnavailable:
            raise
        except Exception as exc:
            raise NotificationStorageUnavailable("Could not retrieve notification.") from exc

    def mark_read(self, scope: Scope, access: AccessContext, notification_id: str) -> Notification | None:
        scopes = self.discovery.authorized_scopes(scope, access)
        try:
            item = self.store.get_for_recipient(scope, access.principal_id, notification_id)
            if item is None or item.id != notification_id or not self._visible(item, scope, access, scopes):
                return None
            updated = self.store.mark_read(scope, access.principal_id, notification_id)
            if updated is None or updated.id != notification_id or not self._visible(updated, scope, access, scopes):
                return None
            return updated
        except DiscoveryUnavailable:
            raise
        except Exception as exc:
            raise NotificationStorageUnavailable("Could not mark notification as read.") from exc

    def _visible(self, item: Notification, scope: Scope, access: AccessContext, grants: frozenset[Scope]) -> bool:
        return (
            item.scope == scope
            and item.recipient_id == access.principal_id
            and bool(item.citations)
            and all(c.scope in grants for c in item.citations)
            and (self.verify_sources is None or self.verify_sources(access, item) is True)
        )

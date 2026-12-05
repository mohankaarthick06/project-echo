"""Register Discovery-owned tables in the team's metadata and reuse its session factory."""

import json
from collections.abc import Sequence
from hashlib import sha256

from sqlalchemy import (
    BigInteger, Boolean, Column, ForeignKey, Index, MetaData, String, Table,
    func, insert, literal, select, tuple_, update,
)
from sqlalchemy.dialects.postgresql import JSONB

from .notifications import InsertOutcome, Notification
from .schemas import Scope


class PostgresNotificationStore:
    """Prepare tables for shared create_all or migrations without executing DDL."""

    def __init__(self, sessions, metadata: MetaData):
        if sessions.kw["bind"].dialect.name != "postgresql":
            raise ValueError("Durable discovery notifications require PostgreSQL.")
        self.sessions = sessions
        self.notices = Table(
            "discovery_notifications", metadata,
            Column("id", String(64), primary_key=True),
            Column("organization_id", String(64), nullable=False),
            Column("project_id", String(64), nullable=False),
            Column("recipient_id", String(255), nullable=False),
            Column("event_id", String(128), nullable=False),
            Column("read", Boolean, nullable=False),
            Column("payload", JSONB, nullable=False),
            Index("ix_discovery_notice_recipient", "organization_id", "project_id", "recipient_id", "id"),
            Index("ix_discovery_notice_event", "organization_id", "project_id", "recipient_id", "event_id"),
        )
        self.claims = Table(
            "discovery_notification_evidence", metadata,
            Column("organization_id", String(64), primary_key=True),
            Column("project_id", String(64), primary_key=True),
            Column("recipient_id", String(255), primary_key=True),
            Column("event_id", String(128), primary_key=True),
            Column("source_organization", String(64), primary_key=True),
            Column("source_project", String(64), primary_key=True),
            Column("document_id", String(255), primary_key=True),
            Column("chunk_id", String(255), primary_key=True),
            Column("notification_id", ForeignKey(self.notices.c.id, ondelete="CASCADE"), nullable=False),
        )

    def insert(self, notification: Notification, *, event_limit: int) -> InsertOutcome:
        key = {
            "organization_id": notification.scope.organization_id, "project_id": notification.scope.project_id,
            "recipient_id": notification.recipient_id, "event_id": notification.event_id,
        }
        evidence = list(notification.evidence_keys())
        event = tuple(key.values())
        lock_bytes = sha256(json.dumps(("echo.discovery.notifications", event)).encode()).digest()[:8]
        lock_key = int.from_bytes(lock_bytes, "big", signed=True)
        with self.sessions.begin() as session:
            session.connection(execution_options={"isolation_level": "READ COMMITTED"})
            session.execute(select(func.pg_advisory_xact_lock(literal(lock_key, type_=BigInteger))))
            related = [self.claims.c[name] == value for name, value in key.items()]
            source = tuple_(self.claims.c.source_organization, self.claims.c.source_project,
                            self.claims.c.document_id, self.claims.c.chunk_id)
            if session.scalar(select(self.claims.c.notification_id).where(*related, source.in_(evidence)).limit(1)):
                return InsertOutcome.DUPLICATE
            count = session.scalar(select(func.count()).select_from(self.notices).filter_by(**key))
            if count >= event_limit:
                return InsertOutcome.EVENT_LIMIT
            payload = notification.model_dump(mode="json", exclude={"scope", "recipient_id", "event_id", "id", "read"})
            session.execute(insert(self.notices).values(**key, id=notification.id, read=notification.read, payload=payload))
            session.execute(insert(self.claims), [
                dict(**key, source_organization=org, source_project=project, document_id=doc_id, chunk_id=chunk_id,
                     notification_id=notification.id)
                for org, project, doc_id, chunk_id in evidence
            ])
        return InsertOutcome.CREATED

    def _recipient(self, scope: Scope, recipient_id: str) -> tuple:
        return (self.notices.c.organization_id == scope.organization_id,
                self.notices.c.project_id == scope.project_id, self.notices.c.recipient_id == recipient_id)

    @staticmethod
    def _record(row) -> Notification:
        return Notification.model_validate(dict(
            row["payload"], id=row["id"], scope={"organization_id": row["organization_id"], "project_id": row["project_id"]},
            recipient_id=row["recipient_id"], event_id=row["event_id"], read=row["read"],
        ))

    def list_for_recipient(
        self, scope: Scope, recipient_id: str, *, after: str | None = None, limit: int | None = None,
    ) -> Sequence[Notification]:
        query = select(self.notices).where(*self._recipient(scope, recipient_id)).order_by(self.notices.c.id).limit(limit)
        if after is not None:
            query = query.where(self.notices.c.id > after)
        with self.sessions() as session:
            return tuple(self._record(row) for row in session.execute(query).mappings())

    def get_for_recipient(self, scope: Scope, recipient_id: str, notification_id: str) -> Notification | None:
        query = select(self.notices).where(*self._recipient(scope, recipient_id), self.notices.c.id == notification_id)
        with self.sessions() as session:
            row = session.execute(query).mappings().one_or_none()
            return None if row is None else self._record(row)

    def mark_read(self, scope: Scope, recipient_id: str, notification_id: str) -> Notification | None:
        query = update(self.notices).where(*self._recipient(scope, recipient_id), self.notices.c.id == notification_id)
        with self.sessions.begin() as session:
            row = session.execute(query.values(read=True).returning(self.notices)).mappings().one_or_none()
            return None if row is None else self._record(row)

"""Development-only authentication and SQLAlchemy scope authorization for Discovery.

WARNING: `dev_authenticate` is a DEVELOPMENT-ONLY placeholder dependency because
Project Echo does not yet include an OIDC/JWT identity provider. Do NOT expose
this unauthenticated header trust directly to untrusted clients in production.
"""

from __future__ import annotations

from fastapi import Header, HTTPException, Request
from sqlalchemy import select

from app.config import get_settings
from app.discovery.providers import Authorization
from app.discovery.schemas import AccessContext, Scope
from app.models import Document, Project


async def dev_authenticate(
    request: Request,
    x_principal_id: str | None = Header(default=None, alias="X-Principal-ID"),
) -> AccessContext:
    """Development-only AccessContext dependency reading X-Principal-ID."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    principal = (x_principal_id or "").strip()
    if not principal:
        if settings.local_mode:
            principal = "dev-local-principal"
        else:
            raise HTTPException(
                status_code=401,
                detail="X-Principal-ID header is required (development auth dependency).",
            )
    return AccessContext(principal_id=principal)


class DatabaseScopeAuthorization(Authorization):
    """Resolves authorized organization/project scopes from persisted Project rows."""

    def __init__(self, sessions) -> None:
        self._sessions = sessions

    def allowed_scopes(self, access: AccessContext) -> frozenset[Scope]:
        """Return scopes registered in SQLAlchemy Project metadata (bounded cleanly)."""
        if not access.principal_id:
            return frozenset()
        with self._sessions() as session:
            rows = session.execute(
                select(Project.organization_id, Project.id).limit(200)
            ).all()
        return frozenset(
            Scope(organization_id=org_id, project_id=proj_id)
            for org_id, proj_id in rows
        )

    def can_read_document(
        self, access: AccessContext, scope: Scope, document_id: str
    ) -> bool:
        """Verify document exists in the authorized scope."""
        if not access.principal_id:
            return False
        with self._sessions() as session:
            found = session.scalar(
                select(Document.id).where(
                    Document.id == document_id,
                    Document.organization_id == scope.organization_id,
                    Document.project_id == scope.project_id,
                )
            )
            return found is not None

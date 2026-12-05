"""Discovery router for the shared FastAPI application.

Register the router with the host's authenticated caller dependency. The host
must construct its AccessContext from authenticated server-side identity.
The shared request-validation and authentication handlers own 422 and 401
envelopes. Enable PATCH in the host's CORS configuration for browser clients.

At bootstrap, supply Member 1's session factory, Document/DocumentIngestion
models, parser and chunker to UploadedDocumentSources. Supply Member 2's
configured RAG container to Member2Retrieval. Bind the shared metadata to
PostgresNotificationStore before the approved schema-init step, and use
verify_notification_sources for ProactiveDiscovery's source verifier. The host's
post-commit issue hook supplies the persisted ID, scope and text to process.
Keep retries bounded at that hook and replay the original ID with fresh grants.
The router intentionally exposes no activity insertion or event replay route.
"""

from collections.abc import Callable
from typing import Annotated, Generic, TypeVar

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .events import MAX_ACTIVITY_LENGTH, NotificationStorageUnavailable, ProactiveDiscovery
from .notifications import Notification
from .schemas import AccessContext, CurrentIssue, Recommendation, Scope, ScopeId
from .service import DiscoveryAccessDenied, DiscoveryUnavailable


T = TypeVar("T")
NotificationId = Annotated[str, Path(pattern=r"^[a-f0-9]{64}$")]
PageCursor = Annotated[str | None, Query(pattern=r"^[a-f0-9]{64}$")]
PageLimit = Annotated[int, Query(ge=1, le=50)]


class Envelope(BaseModel, Generic[T]):
    data: T


class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: ScopeId
    project_id: ScopeId
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(max_length=MAX_ACTIVITY_LENGTH)


class SearchOutput(BaseModel):
    recommendations: tuple[Recommendation, ...]
    unavailable_enrichments: tuple[str, ...]


class NotificationPage(BaseModel):
    items: tuple[Notification, ...]
    next_cursor: str | None


def _scope(organization_id: ScopeId, project_id: ScopeId) -> Scope:
    return Scope(organization_id=organization_id, project_id=project_id)


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _invoke(operation: Callable[[], T]) -> Envelope[T] | JSONResponse:
    try:
        return Envelope(data=operation())
    except DiscoveryAccessDenied:
        return _error(403, "discovery_forbidden", "Access to this discovery scope is denied.")
    except DiscoveryUnavailable as exc:
        msg = (
            str(exc)
            if exc.code == "llm_not_configured"
            else "A required discovery dependency is unavailable."
        )
        return _error(503, exc.code, msg)
    except NotificationStorageUnavailable:
        return _error(503, "notification_storage_unavailable", "Notification storage is unavailable.")


def create_router(proactive: ProactiveDiscovery, authenticate: Callable[..., AccessContext]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/discovery", tags=["discovery"])

    @router.post("/search", response_model=Envelope[SearchOutput])
    def search(payload: SearchInput, access: AccessContext = Depends(authenticate)):
        def run() -> SearchOutput:
            scope = _scope(payload.organization_id, payload.project_id)
            result = proactive.discovery.discover(CurrentIssue(scope=scope, text=payload.text), access)
            return SearchOutput(recommendations=result.recommendations, unavailable_enrichments=result.unavailable_enrichments)

        return _invoke(run)

    @router.get("/notifications", response_model=Envelope[NotificationPage])
    def notifications(
        scope: Scope = Depends(_scope), access: AccessContext = Depends(authenticate),
        limit: PageLimit = 20, cursor: PageCursor = None,
    ):
        def run() -> NotificationPage:
            items, next_cursor = proactive.notification_page(scope, access, limit=limit, after=cursor)
            return NotificationPage(items=items, next_cursor=next_cursor)

        return _invoke(run)

    @router.get("/notifications/{notification_id}", response_model=Envelope[Notification])
    def notification(
        notification_id: NotificationId, scope: Scope = Depends(_scope), access: AccessContext = Depends(authenticate),
    ):
        result = _invoke(lambda: proactive.get_notification(scope, access, notification_id))
        if isinstance(result, Envelope) and result.data is None:
            return _error(404, "notification_not_found", "Notification not found.")
        return result

    @router.patch("/notifications/{notification_id}/read", response_model=Envelope[Notification])
    def read_notification(
        notification_id: NotificationId, scope: Scope = Depends(_scope), access: AccessContext = Depends(authenticate),
    ):
        result = _invoke(lambda: proactive.mark_read(scope, access, notification_id))
        if isinstance(result, Envelope) and result.data is None:
            return _error(404, "notification_not_found", "Notification not found.")
        return result

    return router

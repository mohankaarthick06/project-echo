"""Shared SQLAlchemy database dependency bridging Member 1 `db.py` and Member 3 routers."""

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import Base, make_sessions

__all__ = ["Base", "get_db"]


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a SQLAlchemy Session from the unified application session factory."""
    sessions = getattr(request.app.state, "sessions", None)
    if sessions is None and hasattr(request.app.state, "ingestion"):
        sessions = request.app.state.ingestion.documents.sessions
    if sessions is None:
        settings = get_settings()
        sessions = make_sessions(settings.resolved_database_url())
        if settings.local_mode:
            Base.metadata.create_all(sessions.kw["bind"])
    with sessions() as db:
        yield db

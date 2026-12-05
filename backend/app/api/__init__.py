"""FastAPI API routers for Project Echo."""

from app.api.documents import Ingestion, get_ingestion, router

__all__ = ["Ingestion", "get_ingestion", "router"]

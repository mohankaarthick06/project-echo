"""FastAPI application entrypoint for Project Echo backend."""

from fastapi import FastAPI

from app.api.rag import router as rag_router
from app.config import get_settings


def create_app() -> FastAPI:
    """Create and configure the Project Echo FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Project Echo AI-Powered Organizational Memory System "
            "(RAG & Advanced Retrieval powered by Adaption)"
        ),
    )
    app.include_router(rag_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()

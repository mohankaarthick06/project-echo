"""Shared configuration for Project Echo backend services."""

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Project Echo"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"

    # Mandatory LLM Provider: Adaption
    ADAPTION_API_KEY: str | None = Field(default=None, repr=False)
    ADAPTION_MODEL: str = ""
    ADAPTION_TIMEOUT_SECONDS: float = 30.0
    ADAPTION_MAX_RETRIES: int = 2

    # Shared Hugging Face embedding & reranker configuration
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384
    EMBEDDING_NORMALIZE: bool = True
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"

    # Qdrant vector database
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str | None = Field(default=None, repr=False)
    QDRANT_COLLECTION: str = "project_echo_chunks"

    # RAG & Advanced Retrieval tuning
    RAG_TOP_K: int = 10
    RAG_HYBRID_TOP_K: int = 15
    RAG_RERANK_TOP_K: int = 6
    RAG_MMR_TOP_K: int = 5
    RAG_MMR_LAMBDA: float = 0.7
    RAG_SCORE_THRESHOLD: float = 0.25
    RAG_ENABLE_QUERY_REWRITING: bool = True
    RAG_ENABLE_QUERY_EXPANSION: bool = True
    RAG_ENABLE_COMPRESSION: bool = True
    RAG_MAX_HISTORY_TURNS: int = 6


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

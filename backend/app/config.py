"""Unified application settings for Project Echo."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Shared settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Project Echo"
    APP_VERSION: str = "2.0.0"
    API_V1_PREFIX: str = "/api/v1"

    # Local dev mode & storage
    local_mode: bool = False
    local_data_dir: str = "./data"

    # Database (Member 1 canonical SQLAlchemy infrastructure)
    database_url: str = "postgresql+psycopg://echo:echo@localhost:5432/echo"

    # Vector Database (Qdrant - canonical collection echo_chunks)
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "echo_chunks"
    vector_backend: Literal["auto", "qdrant", "faiss"] = "auto"

    # Knowledge Graph (Neo4j)
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_username: str = "neo4j"
    neo4j_user: str | None = None
    neo4j_password: str = Field(default="", repr=False)

    # Mandatory LLM Provider: Adaption
    ADAPTION_API_KEY: str | None = Field(default=None, repr=False)
    ADAPTION_MODEL: str = ""
    ADAPTION_TIMEOUT_SECONDS: float = 30.0
    ADAPTION_MAX_RETRIES: int = 2

    # Canonical Embeddings & Reranker (Hugging Face)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_backend: Literal["auto", "sentence_transformers", "hash"] = "auto"
    embedding_dimension: int = Field(default=384, gt=0)
    embedding_batch_size: int = Field(default=32, gt=0)
    EMBEDDING_NORMALIZE: bool = True
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"

    # Ingestion & Chunking
    chunk_size: int = Field(default=800, gt=0)
    chunk_overlap: int = Field(default=120, ge=0)
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    max_office_uncompressed_bytes: int = Field(default=100 * 1024 * 1024, gt=0)

    # API & Logging
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]
    log_level: str = "INFO"

    # Audio STT
    stt_provider: Literal["auto", "whisper", "faster_whisper", "speech_recognition", "local"] = "auto"
    whisper_model: str = "base"

    # RAG & Advanced Retrieval tuning
    hybrid_alpha: float = Field(default=0.65, ge=0.0, le=1.0)
    default_org_id: str = "org_demo"
    default_project_id: str = "project_echo"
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

    # Compatibility aliases for Member 2 & Member 4 modules
    @property
    def QDRANT_URL(self) -> str:
        return self.resolved_qdrant_url()

    @property
    def QDRANT_API_KEY(self) -> str | None:
        return self.qdrant_api_key.get_secret_value() if self.qdrant_api_key else None

    @property
    def QDRANT_COLLECTION(self) -> str:
        return self.qdrant_collection

    @property
    def EMBEDDING_MODEL(self) -> str:
        return self.embedding_model

    @property
    def EMBEDDING_DIMENSION(self) -> int:
        return self.embedding_dimension

    @property
    def resolved_neo4j_username(self) -> str:
        return self.neo4j_user or self.neo4j_username

    @model_validator(mode="after")
    def check_chunk_overlap(self) -> Self:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self

    def resolved_database_url(self) -> str:
        default_pg = "postgresql+psycopg://echo:echo@localhost:5432/echo"
        if self.local_mode and self.database_url == default_pg:
            db_path = Path(self.local_data_dir) / "echo.db"
            return f"sqlite:///{db_path.as_posix()}"
        return self.database_url

    def resolved_qdrant_url(self) -> str:
        if self.local_mode and self.qdrant_url == "http://localhost:6333":
            qdrant_path = Path(self.local_data_dir) / "qdrant"
            return f"local://{qdrant_path.as_posix()}"
        return self.qdrant_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

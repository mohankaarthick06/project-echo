from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    local_mode: bool = False
    local_data_dir: str = "./data"

    database_url: str = "postgresql+psycopg://echo:echo@localhost:5432/echo"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "echo_chunks"
    vector_backend: Literal["auto", "qdrant", "faiss"] = "auto"

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_backend: Literal["auto", "sentence_transformers", "fastembed", "hash"] = "auto"
    embedding_dimension: int = Field(default=384, gt=0)
    embedding_batch_size: int = Field(default=32, gt=0)

    chunk_size: int = Field(default=800, gt=0)
    chunk_overlap: int = Field(default=120, ge=0)
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    max_office_uncompressed_bytes: int = Field(default=100 * 1024 * 1024, gt=0)
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]
    log_level: str = "INFO"

    llm_provider: Literal["auto", "groq", "openai", "gemini", "local"] = "auto"
    llm_model: str = ""
    groq_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: SecretStr | None = None

    stt_provider: Literal["auto", "groq", "whisper", "faster_whisper", "speech_recognition", "local"] = "auto"
    whisper_model: str = "base"

    hybrid_alpha: float = Field(default=0.65, ge=0.0, le=1.0)
    default_org_id: str = "org_demo"
    default_project_id: str = "project_echo"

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

from collections.abc import Sequence
import json
import logging
from math import isfinite
from pathlib import Path
from threading import RLock

import numpy as np

from app.config import Settings
from app.schemas import Chunk, ChunkMatch

logger = logging.getLogger(__name__)


class _NoopClient:
    def close(self) -> None:
        return None


class LocalFaissVectorStore:
    """Persistent FAISS/NumPy vector store implementing the QdrantService contract."""

    def __init__(self, storage_dir: str | Path | None, collection: str, dimension: int):
        self.storage_dir = Path(storage_dir) if storage_dir is not None else None
        self.collection = collection
        self.dimension = dimension
        self.client = _NoopClient()
        self._lock = RLock()
        self._records: dict[str, dict] = {}
        self._load()

    def _state_file(self) -> Path | None:
        if self.storage_dir is None:
            return None
        return self.storage_dir / f"{self.collection}.json"

    def _load(self) -> None:
        path = self._state_file()
        if path is not None and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("dimension") != self.dimension:
                    raise ValueError("FAISS vector dimension mismatch")
                self._records = data.get("records", {})
            except ValueError:
                raise
            except Exception as exc:
                logger.warning("Failed to load local vector store %s: %s", path, exc)

    def _save(self) -> None:
        path = self._state_file()
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"dimension": self.dimension, "records": self._records}
        path.write_text(json.dumps(payload), encoding="utf-8")

    def ensure_collection(self) -> None:
        return None

    def ping(self) -> None:
        return None

    def stage_chunks(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("Expected one vector per chunk")
        for vector in vectors:
            self._validate_vector(vector)
        with self._lock:
            for chunk, vector in zip(chunks, vectors, strict=True):
                self._records[chunk.chunk_id] = {
                    "chunk": chunk.model_dump(),
                    "vector": [float(v) for v in vector],
                    "indexed": False,
                }
            self._save()

    def publish_document(self, organization_id: str, project_id: str, document_id: str) -> None:
        with self._lock:
            for record in self._records.values():
                c = record["chunk"]
                if (c["organization_id"], c["project_id"], c["document_id"]) == (
                    organization_id, project_id, document_id
                ):
                    record["indexed"] = True
            self._save()

    def delete_document(self, organization_id: str, project_id: str, document_id: str) -> None:
        with self._lock:
            to_delete = [
                cid for cid, rec in self._records.items()
                if (rec["chunk"]["organization_id"], rec["chunk"]["project_id"], rec["chunk"]["document_id"])
                == (organization_id, project_id, document_id)
            ]
            for cid in to_delete:
                del self._records[cid]
            if to_delete:
                self._save()

    def list_chunks(self, organization_id: str, project_id: str, *, document_id: str | None = None,
                    knowledge_types: Sequence[str] | None = None,
                    limit: int = 100, offset: str | int | None = None) -> tuple[list[Chunk], str | int | None]:
        if not organization_id or not project_id:
            raise ValueError("Both organization_id and project_id are required")
        start = int(offset) if offset is not None else 0
        with self._lock:
            matched = [
                Chunk.model_validate(rec["chunk"])
                for rec in self._records.values()
                if rec.get("indexed")
                and rec["chunk"]["organization_id"] == organization_id
                and rec["chunk"]["project_id"] == project_id
                and (document_id is None or rec["chunk"]["document_id"] == document_id)
                and (not knowledge_types or rec["chunk"]["knowledge_type"] in knowledge_types)
            ]
        page = matched[start:start + limit]
        next_offset = start + limit if start + limit < len(matched) else None
        return page, next_offset

    def search(self, organization_id: str, project_id: str, vector: Sequence[float], *,
               document_id: str | None = None, knowledge_types: Sequence[str] | None = None,
               limit: int = 10) -> list[ChunkMatch]:
        self._validate_vector(vector)
        if not organization_id or not project_id:
            raise ValueError("Both organization_id and project_id are required")
        with self._lock:
            candidates = [
                rec for rec in self._records.values()
                if rec.get("indexed")
                and rec["chunk"]["organization_id"] == organization_id
                and rec["chunk"]["project_id"] == project_id
                and (document_id is None or rec["chunk"]["document_id"] == document_id)
                and (not knowledge_types or rec["chunk"]["knowledge_type"] in knowledge_types)
            ]
        if not candidates:
            return []
        mat = np.asarray([rec["vector"] for rec in candidates], dtype="float32")
        q = np.asarray(list(vector), dtype="float32")
        q_norm = np.linalg.norm(q)
        if q_norm > 0:
            q = q / q_norm
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms > 0, norms, 1.0)
        mat = mat / norms
        try:
            import faiss

            index = faiss.IndexFlatIP(self.dimension)
            index.add(mat)
            k = min(limit, len(candidates))
            scores, indices = index.search(q.reshape(1, -1), k)
            return [
                ChunkMatch(chunk=Chunk.model_validate(candidates[int(idx)]["chunk"]), score=float(score))
                for score, idx in zip(scores[0], indices[0]) if idx >= 0
            ]
        except Exception:
            scores = mat @ q
            top_idx = np.argsort(-scores)[:limit]
            return [
                ChunkMatch(chunk=Chunk.model_validate(candidates[int(idx)]["chunk"]), score=float(scores[int(idx)]))
                for idx in top_idx
            ]

    def _validate_vector(self, vector: Sequence[float]) -> None:
        if len(vector) != self.dimension or not all(map(isfinite, vector)):
            raise ValueError("Invalid vector dimension or values")


class QdrantService:
    def __init__(self, client, collection: str, dimension: int):
        self.client = client
        self.collection = collection
        self.dimension = dimension
        self._lock = RLock()
        self._initialized = False

    @classmethod
    def from_settings(cls, settings: Settings):
        qdrant_url = settings.resolved_qdrant_url()
        if settings.vector_backend == "faiss":
            storage = Path(settings.local_data_dir) / "faiss"
            return LocalFaissVectorStore(storage, settings.qdrant_collection, settings.embedding_dimension)
        try:
            from qdrant_client import QdrantClient
        except ImportError:
            if settings.vector_backend == "qdrant":
                raise
            storage = Path(settings.local_data_dir) / "faiss"
            return LocalFaissVectorStore(storage, settings.qdrant_collection, settings.embedding_dimension)

        if qdrant_url == ":memory:":
            client = QdrantClient(":memory:")
        elif qdrant_url.startswith("local://"):
            local_path = Path(qdrant_url.removeprefix("local://"))
            local_path.mkdir(parents=True, exist_ok=True)
            client = QdrantClient(path=str(local_path))
        else:
            api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
            client = QdrantClient(url=qdrant_url, api_key=api_key, timeout=10)
        return cls(client, settings.qdrant_collection, settings.embedding_dimension)

    def ensure_collection(self) -> None:
        from qdrant_client import models

        with self._lock:
            if self._initialized:
                return
            if not self.client.collection_exists(self.collection):
                try:
                    self.client.create_collection(
                        self.collection, vectors_config=models.VectorParams(size=self.dimension, distance=models.Distance.COSINE),
                    )
                except Exception:
                    if not self.client.collection_exists(self.collection):
                        raise
            info = self.client.get_collection(self.collection)
            params = info.config.params.vectors
            if not isinstance(params, models.VectorParams) or params.size != self.dimension or params.distance != models.Distance.COSINE:
                raise ValueError("Qdrant must use an unnamed cosine vector with the configured embedding dimension")
            fields = {field: models.PayloadSchemaType.KEYWORD for field in ("organization_id", "project_id", "document_id", "knowledge_type")}
            fields["indexed"] = models.PayloadSchemaType.BOOL
            for field, schema in fields.items():
                if field not in info.payload_schema:
                    self.client.create_payload_index(self.collection, field_name=field, field_schema=schema, wait=True)
            self._initialized = True

    def ping(self) -> None:
        self.client.get_collections()

    def stage_chunks(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        from qdrant_client import models

        if len(chunks) != len(vectors):
            raise ValueError("Expected one vector per chunk")
        for vector in vectors:
            self._validate_vector(vector)
        with self._lock:
            self.ensure_collection()
            points = [models.PointStruct(id=chunk.chunk_id, vector=list(vector),
                                        payload={**chunk.model_dump(), "indexed": False})
                      for chunk, vector in zip(chunks, vectors, strict=True)]
            if points:
                self.client.upsert(self.collection, points=points, wait=True)

    def publish_document(self, organization_id: str, project_id: str, document_id: str) -> None:
        with self._lock:
            self.client.set_payload(self.collection, payload={"indexed": True}, wait=True,
                                    points=self._scope(organization_id, project_id, document_id))

    def delete_document(self, organization_id: str, project_id: str, document_id: str) -> None:
        from qdrant_client import models

        with self._lock:
            if self.client.collection_exists(self.collection):
                self.client.delete(self.collection, wait=True, points_selector=models.FilterSelector(
                    filter=self._scope(organization_id, project_id, document_id),
                ))

    def list_chunks(self, organization_id: str, project_id: str, *, document_id: str | None = None,
                    knowledge_types: Sequence[str] | None = None,
                    limit: int = 100, offset: str | int | None = None) -> tuple[list[Chunk], str | int | None]:
        with self._lock:
            self.ensure_collection()
            points, next_offset = self.client.scroll(
                self.collection,
                scroll_filter=self._scope(organization_id, project_id, document_id, knowledge_types=knowledge_types, indexed=True),
                limit=limit, offset=offset, with_payload=True, with_vectors=False,
            )
            return [Chunk.model_validate(point.payload) for point in points], next_offset

    def search(self, organization_id: str, project_id: str, vector: Sequence[float], *,
               document_id: str | None = None, knowledge_types: Sequence[str] | None = None,
               limit: int = 10) -> list[ChunkMatch]:
        self._validate_vector(vector)
        with self._lock:
            self.ensure_collection()
            result = self.client.query_points(
                self.collection, query=list(vector),
                query_filter=self._scope(organization_id, project_id, document_id, knowledge_types=knowledge_types, indexed=True),
                limit=limit, with_payload=True, with_vectors=False,
            )
            return [ChunkMatch(chunk=Chunk.model_validate(point.payload), score=point.score) for point in result.points]

    def _validate_vector(self, vector: Sequence[float]) -> None:
        if len(vector) != self.dimension or not all(map(isfinite, vector)):
            raise ValueError("Invalid Qdrant vector dimension or values")

    @staticmethod
    def _scope(organization_id: str, project_id: str, document_id: str | None, *,
               knowledge_types: Sequence[str] | None = None, indexed: bool = False):
        from qdrant_client import models

        if not organization_id or not project_id:
            raise ValueError("Both organization_id and project_id are required")
        fields: dict[str, object] = {"organization_id": organization_id, "project_id": project_id}
        if document_id is not None:
            fields["document_id"] = document_id
        if indexed:
            fields["indexed"] = True
        must = [models.FieldCondition(key=key, match=models.MatchValue(value=value))
                for key, value in fields.items()]
        if knowledge_types:
            must.append(models.FieldCondition(key="knowledge_type", match=models.MatchAny(any=list(knowledge_types))))
        return models.Filter(must=must)

from collections.abc import Sequence
from hashlib import blake2b
from math import isfinite, sqrt
import re
from threading import Lock


def _hash_embed(texts: Sequence[str], dimension: int) -> list[list[float]]:
    """Deterministic L2-normalized word+char n-gram projection for offline fallback."""
    vectors: list[list[float]] = []
    for text in texts:
        vec = [0.0] * dimension
        tokens = re.findall(r"[a-z0-9_]+", text.lower())
        features = list(tokens)
        for i in range(len(tokens) - 1):
            features.append(f"{tokens[i]}_{tokens[i + 1]}")
        for tok in tokens:
            if len(tok) >= 4:
                for j in range(len(tok) - 2):
                    features.append(f"#{tok[j:j + 3]}")
        for feat in features:
            digest = blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            weight = 1.5 if "_" in feat else (0.6 if feat.startswith("#") else 1.0)
            vec[idx] += sign * weight
        norm = sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [v / norm for v in vec]
        elif dimension > 0:
            vec[0] = 1.0
        vectors.append(vec)
    return vectors


class EmbeddingService:
    def __init__(self, model_name: str, dimension: int, batch_size: int, *, model=None, backend: str = "auto"):
        self.model_name = model_name
        self.dimension = dimension
        self.batch_size = batch_size
        self.backend = backend
        self._model = model
        self._active_backend: str | None = "custom" if model is not None else None
        self._lock = Lock()

    def _init_backend(self) -> None:
        if self._active_backend is not None:
            return
        if self.backend == "hash":
            self._active_backend = "hash"
            return
        if self.backend in ("auto", "sentence_transformers"):
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name, trust_remote_code=False)
                self._active_backend = "sentence_transformers"
                return
            except Exception:
                if self.backend == "sentence_transformers":
                    raise
        if self.backend in ("auto", "fastembed"):
            try:
                from fastembed import TextEmbedding

                fe_model = "BAAI/bge-small-en-v1.5" if self.dimension == 384 else self.model_name
                self._model = TextEmbedding(model_name=fe_model)
                self._active_backend = "fastembed"
                return
            except Exception:
                if self.backend == "fastembed":
                    raise
        self._active_backend = "hash"

    def embed_query(self, text: str) -> list[float]:
        if not text.strip():
            raise ValueError("Cannot generate embedding for empty query text.")
        return self.embed([text.strip()])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embed(texts)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        with self._lock:
            self._init_backend()
            if self._active_backend == "hash":
                return _hash_embed(texts, self.dimension)
            if self._active_backend == "fastembed":
                raw = list(self._model.embed(list(texts), batch_size=self.batch_size))
                result = [[float(v) for v in vec] for vec in raw]
            else:
                get_dimension = getattr(self._model, "get_embedding_dimension", None)
                if get_dimension is None:
                    get_dimension = self._model.get_sentence_embedding_dimension
                if get_dimension() != self.dimension:
                    raise ValueError("The embedding model dimension does not match EMBEDDING_DIMENSION")
                vectors = self._model.encode(
                    list(texts), batch_size=self.batch_size, normalize_embeddings=True,
                    show_progress_bar=False, convert_to_numpy=True,
                )
                result = [[float(value) for value in vector] for vector in vectors]
        if len(result) != len(texts) or any(
            len(vector) != self.dimension or not all(map(isfinite, vector)) for vector in result
        ):
            raise ValueError("The model returned invalid embeddings")
        return result

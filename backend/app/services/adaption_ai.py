"""Optional Adaption AI Adaptive Data & model status service."""

from __future__ import annotations

import json
import logging
import os
import re

from app.config import Settings
from app.errors import AppError

logger = logging.getLogger(__name__)

_QA_GEN_SYSTEM = """You generate grounded enterprise RAG evaluation and training Q&A pairs from organizational snippets.
Return ONLY valid JSON with key "items", where each item has:
{"question": str, "gold_answer": str, "answer_facts": [str], "source_doc_id": str, "question_type": str}."""


class AdaptionService:
    """Adaption AI helper for model status probing and Adaptive Data Q&A augmentation."""

    def __init__(self, settings: Settings, vectors, *, client=None):
        self.settings = settings
        self.vectors = vectors
        self._client = client

    @property
    def _api_key(self) -> str:
        return (self.settings.ADAPTION_API_KEY or os.getenv("ADAPTION_API_KEY") or "").strip()

    @property
    def _model_id(self) -> str:
        return (self.settings.ADAPTION_MODEL or os.getenv("ADAPTION_MODEL") or "gemma-4-26b-a4b-it").strip()

    @property
    def configured(self) -> bool:
        return self._client is not None or bool(self._api_key)

    def _get_client(self):
        if self._client is not None:
            return self._client
        if not self._api_key:
            raise AppError(503, "adaption_not_configured", "Set ADAPTION_API_KEY in .env to use Adaption AI endpoints.")
        from adaption import Adaption

        return Adaption(api_key=self._api_key, timeout=60.0)

    def status(self, *, probe_models: bool = False) -> dict:
        info = {
            "configured": self.configured,
            "default_model": self._model_id,
            "available_models": [],
        }
        if self.configured and probe_models:
            try:
                client = self._get_client()
                models = client.models.list()
                info["available_models"] = [m.id for m in getattr(models, "data", [])]
            except Exception as exc:
                logger.warning("Adaption model probe failed: %s", exc)
                info["probe_error"] = str(exc)
        return info

    def generate_qa_pairs(self, organization_id: str, project_id: str, *, count: int = 5) -> dict:
        """Generate grounded Q&A pairs from indexed project chunks using Adaption AI."""
        chunks, _ = self.vectors.list_chunks(organization_id, project_id, limit=min(max(count * 2, 6), 20))
        if not chunks:
            raise AppError(404, "no_chunks_found", "Index documents in this project before generating Q&A pairs.")

        snippets = "\n\n".join(
            f"[doc_id={c.document_id} | type={c.knowledge_type} | source={c.source_name}]\n{c.content[:500]}"
            for c in chunks[:10]
        )
        client = self._get_client()
        model = self._model_id
        resp = client.responses.create(
            model=model,
            instructions=_QA_GEN_SYSTEM,
            input=f"Generate {count} diverse Q&A pairs grounded strictly in these organizational chunks:\n\n{snippets}",
            temperature=0.2,
            max_output_tokens=1400,
        )
        raw_text = (getattr(resp, "output_text", None) or "").strip()
        fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw_text)
        if fence:
            raw_text = fence.group(1).strip()
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError:
            parsed = {"items": [], "raw_output": raw_text}
        return {
            "model": model,
            "generated_count": len(parsed.get("items", [])),
            "items": parsed.get("items", []),
        }

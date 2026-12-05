"""Adaption-backed query rewriting and bounded query expansion."""

from __future__ import annotations

import logging
import re

from app.llm.adaption_client import LLMServiceError
from app.llm.service import LLMService
from app.rag.prompts import QUERY_EXPANSION_PROMPT, QUERY_REWRITE_PROMPT
from app.schemas.rag import ConversationTurn

logger = logging.getLogger(__name__)

_AMBIGUOUS_REF_RE = re.compile(
    r"\b(it|its|they|them|their|that|this|those|these|earlier|previous|above|same)\b",
    re.IGNORECASE,
)


def needs_rewriting(query: str, history: list[ConversationTurn]) -> bool:
    """Return True when a query is ambiguous or relies on prior conversation context."""
    cleaned = query.strip()
    if not cleaned:
        return False
    if history:
        return True
    if _AMBIGUOUS_REF_RE.search(cleaned):
        return True
    return len(cleaned.split()) < 4


def _format_history_text(history: list[ConversationTurn], max_turns: int = 6) -> str:
    if not history:
        return "None"
    recent = history[-max_turns:]
    lines = [f"{turn.role.capitalize()}: {turn.content}" for turn in recent]
    return "\n".join(lines)


class QueryProcessor:
    """Rewrites ambiguous queries and expands search variants using the centralized LLM service."""

    def __init__(self, llm_service: LLMService, max_expansion_variants: int = 2) -> None:
        self._llm = llm_service
        self._max_variants = max(0, min(max_expansion_variants, 3))

    def rewrite(
        self,
        query: str,
        history: list[ConversationTurn] | None = None,
        force: bool = False,
    ) -> str:
        """Rewrite ambiguous or follow-up queries into standalone retrieval queries."""
        turns = history or []
        cleaned = query.strip()
        if not cleaned:
            return cleaned
        if not force and not needs_rewriting(cleaned, turns):
            return cleaned

        try:
            rewritten = self._llm.invoke_prompt(
                QUERY_REWRITE_PROMPT,
                {
                    "history_text": _format_history_text(turns),
                    "question": cleaned,
                },
                temperature=0.0,
            )
            single_line = " ".join(rewritten.splitlines()).strip().strip('"').strip("'")
            return single_line or cleaned
        except LLMServiceError as exc:
            logger.warning("Query rewrite skipped due to LLM error: %s", exc)
            return cleaned

    def expand(self, query: str) -> list[str]:
        """Generate up to max_variants alternative search queries without excessive LLM calls."""
        cleaned = query.strip()
        if not cleaned or self._max_variants <= 0:
            return []

        try:
            raw = self._llm.invoke_prompt(
                QUERY_EXPANSION_PROMPT,
                {
                    "question": cleaned,
                    "max_variants": self._max_variants,
                },
                temperature=0.2,
            )
        except LLMServiceError as exc:
            logger.warning("Query expansion skipped due to LLM error: %s", exc)
            return []

        variants: list[str] = []
        seen = {cleaned.lower()}
        for line in raw.splitlines():
            candidate = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip().strip('"')
            if candidate and candidate.lower() not in seen:
                seen.add(candidate.lower())
                variants.append(candidate)
            if len(variants) >= self._max_variants:
                break
        return variants

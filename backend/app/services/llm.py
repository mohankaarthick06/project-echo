"""Service-layer adapter delegating all LLM calls to the centralized Adaption LLMService."""

from __future__ import annotations

import json
import logging
import re

from app.config import Settings
from app.errors import AppError
from app.llm.adaption_client import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceError,
    LLMTimeoutError,
)
from app.llm.service import LLMService as CentralizedAdaptionLLMService

logger = logging.getLogger(__name__)


class LLMService:
    """Adapter preserving Member 1's generate_text/generate_json contract over Adaption."""

    def __init__(
        self,
        settings: Settings,
        centralized_service: CentralizedAdaptionLLMService | None = None,
    ) -> None:
        self.settings = settings
        self._centralized = centralized_service or CentralizedAdaptionLLMService(
            settings=settings
        )

    @property
    def provider(self) -> str:
        return "adaption"

    @property
    def model(self) -> str:
        return self._centralized.model_id

    @property
    def is_remote(self) -> bool:
        return self._centralized.is_configured

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> str:
        """Execute chat completion strictly via the centralized Adaption service."""
        try:
            return self._centralized.client.chat_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except LLMConfigurationError as exc:
            raise AppError(503, "llm_not_configured", str(exc)) from exc
        except LLMTimeoutError as exc:
            raise AppError(504, "llm_timeout", str(exc)) from exc
        except LLMRateLimitError as exc:
            raise AppError(429, "llm_rate_limited", str(exc)) from exc
        except LLMServiceError as exc:
            raise AppError(503, "llm_unavailable", str(exc)) from exc

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_tokens: int = 1500,
    ) -> dict | None:
        """Generate structured JSON via the centralized Adaption service."""
        text = self.generate_text(
            system_prompt, user_prompt, temperature=0.0, max_tokens=max_tokens
        )
        cleaned = text.strip()
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
        if fence_match:
            cleaned = fence_match.group(1).strip()
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            brace_start = cleaned.find("{")
            brace_end = cleaned.rfind("}")
            if brace_start != -1 and brace_end > brace_start:
                try:
                    parsed = json.loads(cleaned[brace_start : brace_end + 1])
                    return parsed if isinstance(parsed, dict) else None
                except json.JSONDecodeError:
                    return None
        return None

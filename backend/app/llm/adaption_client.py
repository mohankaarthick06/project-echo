"""Centralized Adaption SDK client wrapper with validation, retries, and safe error handling."""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class LLMServiceError(RuntimeError):
    """Base error raised when an Adaption LLM operation fails."""


class LLMConfigurationError(LLMServiceError):
    """Raised when ADAPTION_API_KEY or ADAPTION_MODEL is missing or invalid."""


class LLMRateLimitError(LLMServiceError):
    """Raised when Adaption returns a rate-limit error after retries."""


class LLMTimeoutError(LLMServiceError):
    """Raised when an Adaption request times out."""


def _is_timeout_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return "timeout" in name or "timed out" in msg


def _is_rate_limit_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    status_code = getattr(exc, "status_code", None)
    return status_code == 429 or "ratelimit" in name or "rate limit" in msg or "429" in msg


class AdaptionClientWrapper:
    """Thread-safe wrapper around the official `adaption.Adaption` Python SDK."""

    def __init__(
        self,
        settings: Settings | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client_factory = client_factory
        self._client: Any = None
        self._verified_models: set[str] = set()

    @property
    def model_id(self) -> str:
        """Return configured ADAPTION_MODEL without falling back to any hardcoded model."""
        return (self._settings.ADAPTION_MODEL or os.getenv("ADAPTION_MODEL") or "").strip()

    @property
    def is_configured(self) -> bool:
        """Return True if both ADAPTION_API_KEY and ADAPTION_MODEL are provided."""
        api_key = (
            self._settings.ADAPTION_API_KEY or os.getenv("ADAPTION_API_KEY") or ""
        ).strip()
        return bool(api_key and self.model_id)

    def _require_credentials(self) -> tuple[str, str]:
        api_key = (
            self._settings.ADAPTION_API_KEY or os.getenv("ADAPTION_API_KEY") or ""
        ).strip()
        model = self.model_id
        if not api_key:
            raise LLMConfigurationError(
                "ADAPTION_API_KEY is not configured. Set it in the environment or .env."
            )
        if not model:
            raise LLMConfigurationError(
                "ADAPTION_MODEL is not configured. Set it in the environment or .env."
            )
        return api_key, model

    def _get_client(self) -> Any:
        api_key, _ = self._require_credentials()
        if self._client is None:
            # Ensure the SDK can also see ADAPTION_API_KEY from Settings if loaded via .env
            if not os.getenv("ADAPTION_API_KEY"):
                os.environ["ADAPTION_API_KEY"] = api_key
            if self._client_factory is not None:
                self._client = self._client_factory()
            else:
                from adaption import Adaption

                try:
                    self._client = Adaption(
                        timeout=self._settings.ADAPTION_TIMEOUT_SECONDS,
                        max_retries=0,
                    )
                except TypeError:
                    self._client = Adaption()
        return self._client

    def list_available_models(self) -> list[str]:
        """Query Adaption for available model IDs."""
        client = self._get_client()
        try:
            response = client.models.list()
            items = getattr(response, "data", response)
            model_ids: list[str] = []
            for item in items or []:
                mid = getattr(item, "id", None) or (
                    item.get("id") if isinstance(item, dict) else None
                )
                if mid:
                    model_ids.append(str(mid))
            return model_ids
        except Exception as exc:
            raise LLMServiceError(
                f"Failed to list Adaption models: {type(exc).__name__}"
            ) from exc

    def verify_model(self) -> bool:
        """Verify the configured ADAPTION_MODEL exists in Adaption's available models."""
        _, model = self._require_credentials()
        if model in self._verified_models:
            return True
        available = self.list_available_models()
        if available and model not in available:
            raise LLMConfigurationError(
                f"Configured ADAPTION_MODEL '{model}' is not in Adaption's available models."
            )
        self._verified_models.add(model)
        return True

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int | None = None,
        verify_model_on_first_call: bool = False,
    ) -> str:
        """Execute a chat completion via the official Adaption SDK with retries and error mapping."""
        _, model = self._require_credentials()
        client = self._get_client()

        if verify_model_on_first_call and model not in self._verified_models:
            self.verify_model()

        max_retries = max(0, int(self._settings.ADAPTION_MAX_RETRIES))
        last_exc: Exception | None = None

        for attempt in range(max_retries + 1):
            try:
                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": messages,
                }
                if temperature is not None:
                    kwargs["temperature"] = temperature
                if max_tokens is not None:
                    kwargs["max_tokens"] = max_tokens

                response = client.chat.completions.create(**kwargs)
                choices = getattr(response, "choices", None)
                if not choices:
                    raise LLMServiceError("Adaption returned an empty choices list.")
                message = getattr(choices[0], "message", None)
                content = getattr(message, "content", None) if message is not None else None
                if not content or not str(content).strip():
                    raise LLMServiceError("Adaption returned an empty message content.")
                return str(content).strip()
            except LLMServiceError:
                raise
            except Exception as exc:
                last_exc = exc
                if _is_timeout_error(exc):
                    if attempt < max_retries:
                        time.sleep(min(2.0**attempt * 0.5, 4.0))
                        continue
                    raise LLMTimeoutError(
                        f"Adaption request timed out after {attempt + 1} attempt(s)."
                    ) from exc
                if _is_rate_limit_error(exc):
                    if attempt < max_retries:
                        time.sleep(min(2.0**attempt, 8.0))
                        continue
                    raise LLMRateLimitError(
                        "Adaption rate limit exceeded after retries."
                    ) from exc
                logger.error("Adaption API error: %s", type(exc).__name__)
                raise LLMServiceError(
                    f"Adaption chat completion failed ({type(exc).__name__})."
                ) from exc

        raise LLMServiceError("Adaption chat completion failed.") from last_exc

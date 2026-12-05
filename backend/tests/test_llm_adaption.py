"""Tests for centralized Adaption LLM integration, LangChain wrapper, and error handling."""

from __future__ import annotations

import logging
import os
from types import SimpleNamespace
import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from app.config import Settings
from app.llm.adaption_client import (
    AdaptionClientWrapper,
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceError,
    LLMTimeoutError,
)
from app.llm.langchain_adaption import AdaptionChatModel
from app.llm.service import LLMService
from app.rag.prompts import RAG_QA_PROMPT


class _FakeModelsResource:
    def __init__(self, model_ids: list[str]) -> None:
        self._model_ids = model_ids

    def list(self):
        return SimpleNamespace(data=[SimpleNamespace(id=m) for m in self._model_ids])


class _FakeCompletionsResource:
    def __init__(self, handler) -> None:
        self._handler = handler
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self._handler(**kwargs)


class _FakeAdaptionClient:
    def __init__(self, handler, model_ids: list[str] | None = None) -> None:
        self.models = _FakeModelsResource(model_ids or ["adaption-test-model"])
        self.chat = SimpleNamespace(completions=_FakeCompletionsResource(handler))


def test_missing_credentials_raise_configuration_error(monkeypatch) -> None:
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    monkeypatch.delenv("ADAPTION_MODEL", raising=False)
    settings = Settings(_env_file=None, ADAPTION_API_KEY="", ADAPTION_MODEL="")
    wrapper = AdaptionClientWrapper(settings=settings)

    assert not wrapper.is_configured
    with pytest.raises(LLMConfigurationError, match="ADAPTION_API_KEY"):
        wrapper.chat_completion([{"role": "user", "content": "Hello"}])


def test_missing_model_raises_configuration_error(monkeypatch) -> None:
    monkeypatch.delenv("ADAPTION_MODEL", raising=False)
    settings = Settings(
        _env_file=None, ADAPTION_API_KEY="pt_test_secret_123", ADAPTION_MODEL=""
    )
    wrapper = AdaptionClientWrapper(settings=settings)

    with pytest.raises(LLMConfigurationError, match="ADAPTION_MODEL"):
        wrapper.chat_completion([{"role": "user", "content": "Hello"}])


def test_adaption_chat_completion_and_langchain_wrapper() -> None:
    def _ok_handler(**kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Grounded answer [1].")
                )
            ]
        )

    fake_sdk = _FakeAdaptionClient(_ok_handler, model_ids=["adaption-pro-1"])
    settings = Settings(
        _env_file=None,
        ADAPTION_API_KEY="pt_test_secret_123",
        ADAPTION_MODEL="adaption-pro-1",
    )
    wrapper = AdaptionClientWrapper(settings=settings, client_factory=lambda: fake_sdk)
    assert wrapper.verify_model() is True

    chat_model = AdaptionChatModel(client=wrapper)
    result = chat_model.invoke(
        [
            SystemMessage(content="System prompt"),
            HumanMessage(content="User question"),
        ]
    )
    assert result.content == "Grounded answer [1]."
    assert fake_sdk.chat.completions.calls[0]["model"] == "adaption-pro-1"

    service = LLMService(client=wrapper, settings=settings)
    prompt_out = service.invoke_prompt(
        RAG_QA_PROMPT,
        {"history": [], "context": "[1] PgBouncer fixed pooling.", "question": "How?"},
    )
    assert prompt_out == "Grounded answer [1]."


def test_verify_model_rejects_unavailable_model() -> None:
    fake_sdk = _FakeAdaptionClient(lambda **_: None, model_ids=["model-a", "model-b"])
    settings = Settings(
        _env_file=None,
        ADAPTION_API_KEY="pt_test_secret_123",
        ADAPTION_MODEL="nonexistent-model",
    )
    wrapper = AdaptionClientWrapper(settings=settings, client_factory=lambda: fake_sdk)

    with pytest.raises(LLMConfigurationError, match="nonexistent-model"):
        wrapper.verify_model()


def test_empty_response_raises_service_error() -> None:
    fake_sdk = _FakeAdaptionClient(lambda **_: SimpleNamespace(choices=[]))
    settings = Settings(
        _env_file=None,
        ADAPTION_API_KEY="pt_test_secret_123",
        ADAPTION_MODEL="adaption-pro-1",
    )
    wrapper = AdaptionClientWrapper(settings=settings, client_factory=lambda: fake_sdk)

    with pytest.raises(LLMServiceError, match="empty choices"):
        wrapper.chat_completion([{"role": "user", "content": "Hello"}])


def test_timeout_and_rate_limit_mapping_and_no_secret_leak(caplog) -> None:
    class _TimeoutExc(TimeoutError):
        pass

    class _RateLimitExc(Exception):
        status_code = 429

    secret = "pt_live_super_secret_should_never_appear"

    settings = Settings(
        _env_file=None,
        ADAPTION_API_KEY=secret,
        ADAPTION_MODEL="adaption-pro-1",
        ADAPTION_MAX_RETRIES=0,
    )

    timeout_sdk = _FakeAdaptionClient(lambda **_: (_ for _ in ()).throw(_TimeoutExc("timed out")))
    timeout_wrapper = AdaptionClientWrapper(settings=settings, client_factory=lambda: timeout_sdk)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(LLMTimeoutError):
            timeout_wrapper.chat_completion([{"role": "user", "content": "Hi"}])

    rate_sdk = _FakeAdaptionClient(lambda **_: (_ for _ in ()).throw(_RateLimitExc("429")))
    rate_wrapper = AdaptionClientWrapper(settings=settings, client_factory=lambda: rate_sdk)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(LLMRateLimitError):
            rate_wrapper.chat_completion([{"role": "user", "content": "Hi"}])

    assert secret not in caplog.text
    assert secret not in repr(settings)


@pytest.mark.skipif(
    not (os.getenv("ADAPTION_API_KEY") and os.getenv("ADAPTION_MODEL")),
    reason="Real Adaption integration test requires ADAPTION_API_KEY and ADAPTION_MODEL.",
)
def test_real_adaption_api_integration() -> None:
    """Live Adaption SDK smoke test executed when real credentials are configured."""
    settings = Settings()
    wrapper = AdaptionClientWrapper(settings=settings)
    assert wrapper.verify_model() is True
    reply = wrapper.chat_completion(
        [
            {"role": "system", "content": "Reply concisely in one sentence."},
            {"role": "user", "content": "Confirm you are operational."},
        ]
    )
    assert len(reply.strip()) > 0

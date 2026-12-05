"""Centralized LLM service ensuring all modules use Adaption via one shared interface."""

from __future__ import annotations

from functools import lru_cache
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate

from app.config import Settings, get_settings
from app.llm.adaption_client import AdaptionClientWrapper
from app.llm.langchain_adaption import AdaptionChatModel
from app.schemas.rag import ConversationTurn


class LLMService:
    """Single centralized entry point for all Adaption + LangChain LLM calls."""

    def __init__(
        self,
        client: AdaptionClientWrapper | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client = client or AdaptionClientWrapper(settings=self._settings)
        self._chat_model = AdaptionChatModel(client=self._client)

    @property
    def client(self) -> AdaptionClientWrapper:
        return self._client

    @property
    def chat_model(self) -> AdaptionChatModel:
        return self._chat_model

    @property
    def is_configured(self) -> bool:
        return self._client.is_configured

    @property
    def model_id(self) -> str:
        return self._client.model_id

    def invoke_prompt(
        self,
        prompt: ChatPromptTemplate,
        variables: dict,
        temperature: float = 0.1,
    ) -> str:
        """Format a LangChain ChatPromptTemplate and execute it via AdaptionChatModel."""
        formatted = prompt.format_messages(**variables)
        model = (
            self._chat_model
            if temperature == self._chat_model.temperature
            else AdaptionChatModel(client=self._client, temperature=temperature)
        )
        result = model.invoke(formatted)
        return str(result.content).strip()

    @staticmethod
    def turns_to_langchain_history(turns: list[ConversationTurn]) -> list[BaseMessage]:
        """Convert stored conversation turns into LangChain message history."""
        history: list[BaseMessage] = []
        for turn in turns:
            if turn.role == "user":
                history.append(HumanMessage(content=turn.content))
            else:
                history.append(AIMessage(content=turn.content))
        return history


@lru_cache(maxsize=1)
def _default_llm_service() -> LLMService:
    return LLMService(settings=get_settings())


def get_llm_service(settings: Settings | None = None) -> LLMService:
    """Return a cached default LLMService or one bound to explicit settings."""
    if settings is None:
        return _default_llm_service()
    return LLMService(settings=settings)

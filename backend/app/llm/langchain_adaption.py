"""Custom LangChain BaseChatModel wrapper backed by the centralized Adaption client."""

from __future__ import annotations

from typing import Any
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict, Field

from app.llm.adaption_client import AdaptionClientWrapper


def _langchain_messages_to_adaption(messages: list[BaseMessage]) -> list[dict[str, str]]:
    """Convert LangChain BaseMessage objects to Adaption chat completion message dicts."""
    converted: list[dict[str, str]] = []
    for msg in messages:
        if isinstance(msg, SystemMessage):
            role = "system"
        elif isinstance(msg, HumanMessage):
            role = "user"
        elif isinstance(msg, AIMessage):
            role = "assistant"
        else:
            role = "user"
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        converted.append({"role": role, "content": content})
    return converted


class AdaptionChatModel(BaseChatModel):
    """LangChain-compatible ChatModel delegating all inference to AdaptionClientWrapper."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    client: AdaptionClientWrapper = Field(exclude=True)
    temperature: float = 0.1
    max_tokens: int | None = None

    @property
    def _llm_type(self) -> str:
        return "adaption"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {
            "provider": "adaption",
            "model": self.client.model_id,
            "temperature": self.temperature,
        }

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Invoke Adaption chat completions and wrap the output in a LangChain ChatResult."""
        payload = _langchain_messages_to_adaption(messages)
        text = self.client.chat_completion(
            messages=payload,
            temperature=kwargs.get("temperature", self.temperature),
            max_tokens=kwargs.get("max_tokens", self.max_tokens),
        )
        if stop:
            for token in stop:
                if token in text:
                    text = text.split(token, 1)[0].rstrip()
        generation = ChatGeneration(message=AIMessage(content=text))
        return ChatResult(
            generations=[generation],
            llm_output={"provider": "adaption", "model": self.client.model_id},
        )

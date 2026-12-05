import json
import logging
import re

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class LLMService:
    """Configurable LLM client supporting Groq, OpenAI-compatible, Gemini, and local fallback."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.provider = self._resolve_provider()
        self.model = self._resolve_model()

    def _resolve_provider(self) -> str:
        req = self.settings.llm_provider
        if req != "auto":
            if req == "groq" and self.settings.groq_api_key:
                return "groq"
            if req == "openai" and self.settings.openai_api_key:
                return "openai"
            if req == "gemini" and self.settings.gemini_api_key:
                return "gemini"
            return "local"
        if self.settings.groq_api_key and self.settings.groq_api_key.get_secret_value():
            return "groq"
        if self.settings.openai_api_key and self.settings.openai_api_key.get_secret_value():
            return "openai"
        if self.settings.gemini_api_key and self.settings.gemini_api_key.get_secret_value():
            return "gemini"
        return "local"

    def _resolve_model(self) -> str:
        if self.settings.llm_model:
            return self.settings.llm_model
        if self.provider == "groq":
            return "llama-3.3-70b-versatile"
        if self.provider == "openai":
            return "gpt-4o-mini"
        if self.provider == "gemini":
            return "gemini-2.5-flash"
        return "local-extractive"

    @property
    def is_remote(self) -> bool:
        return self.provider != "local"

    def generate_text(self, system_prompt: str, user_prompt: str, *,
                      temperature: float = 0.1, max_tokens: int = 1024) -> str | None:
        if self.provider == "local":
            return None
        try:
            if self.provider == "groq":
                return self._call_groq(system_prompt, user_prompt, temperature, max_tokens)
            if self.provider == "openai":
                return self._call_openai(system_prompt, user_prompt, temperature, max_tokens)
            if self.provider == "gemini":
                return self._call_gemini(system_prompt, user_prompt, temperature, max_tokens)
        except Exception as exc:
            logger.warning("LLM provider '%s' failed (%s); falling back to local mode.", self.provider, exc)
        return None

    def generate_json(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 1500) -> dict | None:
        text = self.generate_text(system_prompt, user_prompt, temperature=0.0, max_tokens=max_tokens)
        if not text:
            return None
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
                    parsed = json.loads(cleaned[brace_start:brace_end + 1])
                    return parsed if isinstance(parsed, dict) else None
                except json.JSONDecodeError:
                    return None
        return None

    def _call_groq(self, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> str:
        from groq import Groq

        api_key = self.settings.groq_api_key.get_secret_value()
        client = Groq(api_key=api_key, timeout=45.0)
        resp = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return (resp.choices[0].message.content or "").strip()

    def _call_openai(self, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> str:
        api_key = self.settings.openai_api_key.get_secret_value()
        url = self.settings.openai_base_url.rstrip("/") + "/chat/completions"
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return (data["choices"][0]["message"]["content"] or "").strip()

    def _call_gemini(self, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> str:
        api_key = self.settings.gemini_api_key.get_secret_value()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                url,
                params={"key": api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
                },
            )
            resp.raise_for_status()
            data = resp.json()
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()

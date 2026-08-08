"""LLM access with a graceful offline fallback.

``OpenAIProvider`` is used whenever ``OPENAI_API_KEY`` is set. Without a key (or
when the API call fails) the interview engine falls back to its deterministic
rule-based questioning, so the service always answers the API contract.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Protocol

import httpx

from app.config import Settings, settings

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class LLMProvider(Protocol):
    name: str

    def complete_json(self, system: str, messages: list[dict[str, str]]) -> dict[str, Any]: ...


class OpenAIProvider:
    name = "openai"

    def __init__(self, config: Settings) -> None:
        self._config = config
        self._client = httpx.Client(
            base_url=config.openai_base_url,
            timeout=config.request_timeout,
            headers={"Authorization": f"Bearer {config.openai_api_key}"},
        )

    def complete_json(self, system: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        payload = {
            "model": self._config.openai_model,
            "temperature": self._config.temperature,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, *messages],
        }
        try:
            response = self._client.post("/chat/completions", json=payload)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMError(f"model returned non-JSON content: {content[:200]}") from exc
        if not isinstance(parsed, dict):
            raise LLMError("model returned JSON that is not an object")
        return parsed

    def close(self) -> None:
        self._client.close()


def build_provider(config: Settings | None = None) -> LLMProvider | None:
    config = config or settings
    if not config.llm_enabled:
        logger.warning("OPENAI_API_KEY not set — using deterministic interview engine")
        return None
    return OpenAIProvider(config)

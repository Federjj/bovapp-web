"""Clientes HTTP async para OpenAI y DeepSeek.

Ambos exponen la misma API (chat completions con function calling), así que
usamos un solo cliente parametrizable con base_url + api_key + modelo default.

Para Fase 4.1 (no streaming) usamos `chat()`. Cuando agreguemos streaming en
4.1b/4.3 agregaremos `chat_stream()` que devuelve un AsyncIterator de chunks.
"""
from __future__ import annotations

from typing import Any

import httpx

from bovapp.config import get_settings


class LLMError(Exception):
    """Falla del LLM provider (red, auth, rate limit, etc.)."""


class LLMClient:
    """Cliente para APIs estilo OpenAI Chat Completions.

    DeepSeek implementa exactamente esta misma API, por eso solo cambia
    `base_url`, `api_key` y `default_model`.
    """

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        default_model: str,
        timeout: float = 60.0,
        provider_name: str = "llm",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.default_model = default_model
        self.timeout = timeout
        self.provider_name = provider_name

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise LLMError(
                f"Falta API key de {self.provider_name}. "
                f"Configurala en Backend/.env y reinicia el container."
            )
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Hace una request a /chat/completions y devuelve la respuesta JSON cruda.

        El caller decide qué hacer con `choices[0].message` (puede tener content,
        tool_calls, o ambos).
        """
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
        if tool_choice:
            payload["tool_choice"] = tool_choice
        if max_tokens:
            payload["max_tokens"] = max_tokens

        async with httpx.AsyncClient(timeout=self.timeout) as http:
            try:
                res = await http.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers=self._headers(),
                )
            except httpx.HTTPError as exc:
                raise LLMError(
                    f"Error de red llamando a {self.provider_name}: {exc}"
                ) from exc

        if res.status_code >= 400:
            raise LLMError(
                f"{self.provider_name} respondió HTTP {res.status_code}: {res.text[:500]}"
            )
        return res.json()


# Singletons inicializados lazy (al primer uso)
_openai: LLMClient | None = None
_deepseek: LLMClient | None = None


def openai_client() -> LLMClient:
    global _openai
    if _openai is None:
        s = get_settings()
        _openai = LLMClient(
            base_url="https://api.openai.com/v1",
            api_key=s.openai_api_key,
            default_model=s.openai_model,
            provider_name="openai",
        )
    return _openai


def deepseek_client() -> LLMClient:
    global _deepseek
    if _deepseek is None:
        s = get_settings()
        _deepseek = LLMClient(
            base_url="https://api.deepseek.com/v1",
            api_key=s.deepseek_api_key,
            default_model=s.deepseek_model,
            provider_name="deepseek",
        )
    return _deepseek

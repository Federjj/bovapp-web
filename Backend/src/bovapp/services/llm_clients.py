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
        default_reasoning_effort: str = "",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.default_model = default_model
        self.timeout = timeout
        self.provider_name = provider_name
        # Si está seteado, lo agregamos al payload como `reasoning_effort`. Solo
        # aplica a modelos que lo soportan (GPT-5 series, o-series). Para los
        # que no lo soportan dejar "" — no se manda.
        self.default_reasoning_effort = default_reasoning_effort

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
        reasoning_effort: str | None = None,
    ) -> dict[str, Any]:
        """Hace una request a /chat/completions y devuelve la respuesta JSON cruda.

        El caller decide qué hacer con `choices[0].message` (puede tener content,
        tool_calls, o ambos).

        `reasoning_effort` (override por-llamada): "minimal" / "low" / "medium" /
        "high" / "xhigh". Solo lo mandamos si el caller lo pasa O si el cliente
        tiene un default seteado. Modelos sin reasoning lo ignoran o tiran error,
        así que solo activarlo cuando uses GPT-5 / o-series.
        """
        # Solo aplicar el `reasoning_effort` por default cuando NO se está usando
        # un model override (ej. Vision usa gpt-4o que no soporta reasoning, aunque
        # el modelo principal sí). Si el caller pasa explícitamente `reasoning_effort`,
        # respetar ese valor.
        if reasoning_effort is not None:
            effort = reasoning_effort
        elif model is None or model == self.default_model:
            effort = self.default_reasoning_effort
        else:
            effort = ""
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
        }
        # Los modelos con reasoning ignoran `temperature` y a veces se quejan si
        # se lo mandás. Solo lo incluimos cuando NO usamos reasoning.
        if not effort:
            payload["temperature"] = temperature
        else:
            payload["reasoning_effort"] = effort
        if tools:
            payload["tools"] = tools
        if tool_choice:
            payload["tool_choice"] = tool_choice
        if max_tokens:
            # Modelos con reasoning (GPT-5 series, o-series) usan
            # `max_completion_tokens`. Modelos legacy (gpt-4o, gpt-4o-mini)
            # usan `max_tokens`. Detectamos por nombre del modelo + presencia
            # de reasoning_effort: si seteamos reasoning_effort, asumimos que
            # es modelo nuevo y usamos la key nueva.
            effective_model = (model or self.default_model).lower()
            uses_completion_tokens = (
                bool(effort)
                or effective_model.startswith("gpt-5")
                or effective_model.startswith("o1")
                or effective_model.startswith("o3")
                or effective_model.startswith("o4")
            )
            if uses_completion_tokens:
                payload["max_completion_tokens"] = max_tokens
            else:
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
            default_reasoning_effort=s.openai_reasoning_effort,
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

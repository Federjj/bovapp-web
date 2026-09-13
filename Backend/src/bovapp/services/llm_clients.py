"""Clientes HTTP async para OpenAI y DeepSeek.

Ambos exponen la misma API (chat completions con function calling), así que
usamos un solo cliente parametrizable con base_url + api_key + modelo default.

Para Fase 4.1 (no streaming) usamos `chat()`. Cuando agreguemos streaming en
4.1b/4.3 agregaremos `chat_stream()` que devuelve un AsyncIterator de chunks.
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx

from bovapp.config import get_settings


class LLMError(Exception):
    """Falla del LLM provider (red, auth, rate limit, etc.)."""


# HTTP status transitorios: vale la pena reintentar (el server está saturado o
# tuvo un hipo). Los 4xx de cliente (400/401/403) NO se reintentan: reintentar
# no los arregla y solo agrega latencia.
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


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
        max_retries: int = 2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.default_model = default_model
        self.timeout = timeout
        self.provider_name = provider_name
        # Reintentos ante fallas TRANSITORIAS (timeout, conexión cortada, 5xx,
        # 429). Un solo hipo de red de DeepSeek antes tumbaba el turno entero;
        # ahora reintentamos con backoff. NO reintenta 4xx de cliente.
        self.max_retries = max_retries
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
        # se lo mves. Solo lo incluimos cuando NO usamos reasoning.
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

        # Loop de reintentos: una falla transitoria (timeout, conexión cortada,
        # 5xx, 429) antes mataba TODO el turno del agente — que ya pudo haber
        # hecho 10+ tool calls (ej. rentabilidad anual consultando calendario
        # mes por mes). Ahora reintentamos con backoff exponencial (0.5s, 1s).
        headers = self._headers()
        url = f"{self.base_url}/chat/completions"
        last_error = ""
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as http:
                    res = await http.post(url, json=payload, headers=headers)
            except httpx.TimeoutException as exc:
                # Un timeout ya gastó `self.timeout` segundos (caro). Lo
                # reintentamos UNA sola vez para no dejar al usuario esperando
                # varios minutos (a diferencia de un corte de conexión, que
                # falla rápido y sí conviene reintentar más veces).
                last_error = (
                    f"Error de red llamando a {self.provider_name}: "
                    f"timeout tras {self.timeout:.0f}s"
                )
                if attempt < 1:
                    await asyncio.sleep(0.5)
                    continue
                raise LLMError(last_error) from exc
            except httpx.HTTPError as exc:
                last_error = f"Error de red llamando a {self.provider_name}: {exc}"
                if attempt < self.max_retries:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                raise LLMError(last_error) from exc

            if res.status_code in _RETRYABLE_STATUS and attempt < self.max_retries:
                last_error = (
                    f"{self.provider_name} respondió HTTP {res.status_code} "
                    f"(transitorio, reintentando)"
                )
                await asyncio.sleep(0.5 * (2 ** attempt))
                continue

            if res.status_code >= 400:
                raise LLMError(
                    f"{self.provider_name} respondió HTTP {res.status_code}: {res.text[:500]}"
                )
            return res.json()

        # Agotamos los reintentos por 5xx/429 repetidos (los httpx.HTTPError ya
        # levantaron adentro del loop). Levantamos el último error visto.
        raise LLMError(last_error or f"{self.provider_name}: falló tras reintentos")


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
            # Web/chat largo: turnos con muchos tool calls acumulan contexto
            # grande y deepseek-v4-pro (con razonamiento) tarda más. 60s se
            # quedaba corto. 120s de aire para consultas MUY complejas (ej.
            # rentabilidad anual consultando calendario mes por mes). Los
            # reintentos cubren los cortes de conexión transitorios.
            timeout=120.0,
        )
    return _deepseek

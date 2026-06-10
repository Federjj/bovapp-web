"""Formatter / humanizer: OpenAI toma el output del agente y lo presenta bonito.

El agente DeepSeek devuelve texto bastante decente, pero a veces tira frases técnicas
o se repite. El formatter lo limpia para que quede listo para mostrar al usuario
(y luego sintetizar a voz cuando tengamos ElevenLabs TTS en Fase 4.2).
"""
from __future__ import annotations

from dataclasses import dataclass

from bovapp.services.llm_clients import LLMError, openai_client
from bovapp.services.prompts import formatter_prompt


@dataclass(slots=True)
class FormatterResult:
    text: str
    tokens_prompt: int = 0
    tokens_completion: int = 0


async def humanize_response(
    user_message: str,
    agent_text: str,
    tool_calls_summary: str = "",
    *,
    user_name: str = "el usuario",
) -> FormatterResult:
    """Convierte el texto crudo del agente en una respuesta natural y breve."""
    if not agent_text:
        return FormatterResult(text="Listo.")

    user_part = f"Pedido original del usuario: {user_message}\n\n"
    agent_part = f"Lo que hizo el ejecutor:\n{agent_text}"
    if tool_calls_summary:
        agent_part += f"\n\nResumen técnico:\n{tool_calls_summary}"

    try:
        response = await openai_client().chat(
            messages=[
                {"role": "system", "content": formatter_prompt(user_name=user_name)},
                {"role": "user", "content": user_part + agent_part},
            ],
            temperature=0.5,
            max_tokens=1200,  # ↑ era 300. Respuestas con tablas/listas largas
                              # se cortaban a la mitad.
        )
    except LLMError:
        # Si falla el formatter, devolvemos el texto del agente sin modificar
        return FormatterResult(text=agent_text)

    msg = response["choices"][0]["message"]
    usage = response.get("usage") or {}
    text = (msg.get("content") or agent_text).strip()
    # Nota: el frontend del chat ahora renderiza markdown via react-markdown,
    # así que NO strippeamos — dejamos pasar **bold**, listas, etc. para que
    # se vean lindas en el bubble.
    return FormatterResult(
        text=text,
        tokens_prompt=int(usage.get("prompt_tokens") or 0),
        tokens_completion=int(usage.get("completion_tokens") or 0),
    )

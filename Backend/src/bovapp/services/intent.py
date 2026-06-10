"""Intent classifier: OpenAI rápido que decide qué hacer con el mensaje.

Tipos de output:
- "chitchat": saludo / charla casual → respuesta directa, no pasa por DeepSeek.
- "execute": pedido operativo → pasa al agente con la instrucción reformulada y
   las fechas relativas ya resueltas a fechas ISO.

Para resolver referencias contextuales ("este mes", "y qué bus perdió más"),
recibe los últimos N mensajes de la conversación.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Literal

from bovapp.models import Message, MessageRole
from bovapp.services.llm_clients import LLMError, openai_client
from bovapp.services.prompts import intent_prompt

CONTEXT_MESSAGES = 6  # cuántos mensajes recientes mandar al classifier

IntentKind = Literal["chitchat", "execute"]


@dataclass(slots=True)
class IntentResult:
    kind: IntentKind
    acknowledgment: str
    # Cuando kind == "execute"
    instruction: str = ""
    # Cuando kind == "chitchat"
    final_response: str = ""
    tokens_prompt: int = 0
    tokens_completion: int = 0


_FALLBACK_ACK = "Pensando…"


async def classify_intent(
    user_message: str,
    history: list[Message],
    today: date,
    *,
    user_name: str = "el usuario",
) -> IntentResult:
    """Devuelve la clasificación del mensaje. Tolerante a fallos (fallback razonable)."""
    context_str = _format_history(history)
    user_payload = (
        f"Contexto reciente:\n{context_str}\n\n"
        f"Mensaje actual del usuario: {user_message}"
    )

    try:
        response = await openai_client().chat(
            messages=[
                {"role": "system", "content": intent_prompt(today, user_name=user_name)},
                {"role": "user", "content": user_payload},
            ],
            temperature=0.3,
            max_tokens=1500,  # ↑ era 600. Comandos largos del user pueden
                              # generar instructions más extensas.
        )
    except LLMError:
        # Si OpenAI falla, tratamos como "execute" con el mensaje original
        return IntentResult(
            kind="execute",
            acknowledgment=_FALLBACK_ACK,
            instruction=user_message,
        )

    msg = response["choices"][0]["message"]
    raw = (msg.get("content") or "").strip()
    usage = response.get("usage") or {}

    parsed = _try_parse_json(raw)
    if parsed is None:
        return IntentResult(
            kind="execute",
            acknowledgment=_FALLBACK_ACK,
            instruction=user_message,
            tokens_prompt=int(usage.get("prompt_tokens") or 0),
            tokens_completion=int(usage.get("completion_tokens") or 0),
        )

    kind_raw = str(parsed.get("kind") or "").lower().strip()
    kind: IntentKind = "chitchat" if kind_raw == "chitchat" else "execute"
    ack = str(parsed.get("acknowledgment") or "").strip()
    instruction = str(parsed.get("instruction") or "").strip()
    final_response = str(parsed.get("final_response") or "").strip()

    # Saneamiento: si dice chitchat pero no dio final_response, usar ack como respuesta
    if kind == "chitchat" and not final_response:
        final_response = ack or "Hola."
    # ENFORCEMENT: para chitchat el ack SIEMPRE debe ir vacío — el modelo a veces
    # lo ignora aunque el prompt lo diga claro. Mejor forzarlo acá.
    if kind == "chitchat":
        ack = ""
    # Si dice execute pero no dio instruction, usar el mensaje del usuario
    if kind == "execute" and not instruction:
        instruction = user_message
    # Si execute pero ack vacío, fallback
    if kind == "execute" and not ack:
        ack = _FALLBACK_ACK

    # Limpieza de markdown: el modelo a veces escribe "**Sia**" / "*algo*" /
    # "`code`" en la respuesta. El frontend del chat NO renderiza markdown — se
    # ve literal. Strip de los marcadores más comunes.
    final_response = _strip_markdown_inline(final_response)
    ack = _strip_markdown_inline(ack)

    return IntentResult(
        kind=kind,
        acknowledgment=ack,
        instruction=instruction,
        final_response=final_response,
        tokens_prompt=int(usage.get("prompt_tokens") or 0),
        tokens_completion=int(usage.get("completion_tokens") or 0),
    )


def _strip_markdown_inline(text: str) -> str:
    """Quita marcadores markdown inline (**, *, `) que no se renderizan en el
    chat. Conserva el contenido — solo borra los marcadores. No toca enlaces
    [texto](url) porque esos los maneja el formatter por separado."""
    if not text or ("**" not in text and "*" not in text and "`" not in text):
        return text
    import re
    # **bold** y __bold__ → bold
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    # *italic* o _italic_ (sin tocar asteriscos sueltos)
    text = re.sub(r"(?<!\w)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\w)", r"\1", text)
    text = re.sub(r"(?<!\w)_(?!\s)([^_\n]+?)(?<!\s)_(?!\w)", r"\1", text)
    # `code` → code
    text = re.sub(r"`([^`]+?)`", r"\1", text)
    return text


def _format_history(history: list[Message]) -> str:
    """Convierte los últimos N mensajes a un string compacto para el prompt."""
    if not history:
        return "(sin historial previo)"
    lines: list[str] = []
    for m in history[-CONTEXT_MESSAGES:]:
        if m.role == MessageRole.USER and m.content:
            lines.append(f"Usuario: {m.content.strip()}")
        elif m.role == MessageRole.ASSISTANT and m.content:
            # Truncar respuestas largas del assistant
            content = m.content.strip()
            if len(content) > 240:
                content = content[:237] + "…"
            lines.append(f"Asistente: {content}")
    return "\n".join(lines) if lines else "(sin historial previo)"


def _try_parse_json(text: str) -> dict | None:
    if not text:
        return None
    candidates = [text]
    if "```" in text:
        start = text.find("{")
        end = text.rfind("}")
        if 0 <= start < end:
            candidates.insert(0, text[start : end + 1])
    for c in candidates:
        try:
            obj = json.loads(c)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None

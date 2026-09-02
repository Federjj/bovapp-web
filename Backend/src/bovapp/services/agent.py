"""Agente ejecutor: loop DeepSeek + tool calling.

Recibe la `instruction` (del intent classifier) y el contexto histórico de la
conversación. Llama a DeepSeek en un loop:
  - LLM genera mensaje → puede ser texto final, o pedir tool_calls
  - Si hay tool_calls, los ejecutamos y agregamos los resultados al historial
  - Re-llamamos al LLM con el historial actualizado
  - Hasta que el LLM devuelve solo texto (sin tool_calls)
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import Bus, Message, MessageRole
from bovapp.services.llm_clients import LLMError, deepseek_client, openai_client
from bovapp.services.prompts import agent_prompt
from bovapp.services.tool_executor import execute_tool
from bovapp.services.tool_schemas import TOOLS

MAX_ITERATIONS = 12  # safety: tope de rondas tool-call → ejecutar → re-llamar.
# Histórico: era 6. Lo subimos a 12 porque consultas complejas (varios
# buses + cálculos + verificación de datos) legítimamente necesitan más
# rondas. 12 sigue siendo un fusible de seguridad razonable.
MAX_HISTORY_MESSAGES = 30  # cuántos mensajes pasados meter como contexto


@dataclass(slots=True)
class ToolCallRecord:
    name: str
    args: dict[str, Any]
    result: dict[str, Any]


@dataclass(slots=True)
class AgentResult:
    final_text: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    raw_assistant_messages: list[dict[str, Any]] = field(default_factory=list)
    tokens_prompt: int = 0
    tokens_completion: int = 0


# Callback que el WS handler puede pasar para notificar cada tool call al cliente
OnToolCall = Callable[[str, dict[str, Any], dict[str, Any]], Awaitable[None]] | None


async def run_agent(
    instruction: str,
    history: list[Message],
    db: AsyncSession,
    today: date,
    on_tool_call: OnToolCall = None,
    current_user_id: UUID | None = None,
    slides_mode: bool = False,
    *,
    user_name: str = "el usuario",
    quick_mode: bool = False,
) -> AgentResult:
    """Corre el loop del agente. Devuelve resultado con texto final + log de tools.

    `slides_mode`: si True, el system prompt incluye un override masivo que
    fuerza al agent a usar `generate_slide_preview` (en lugar de la combo
    `confirm_data_for_document` + `generate_document`) cuando el pedido es
    de armar slides/reportes. Es el toggle "Slides" del frontend.
    `user_name`: display_name del usuario para que Sia se dirija por nombre.
    `quick_mode`: si True, usa **gpt-4o-mini** (rápido, ~500ms) en lugar de
    DeepSeek (más lento, ~1-2s). Pensado para el asistente rápido por voz
    de la app móvil. La web sigue usando DeepSeek.
    """
    # En quick_mode (voz) inyectamos la FLOTA REAL en el prompt para que el
    # modelo resuelva el bus sin gastar un round-trip llamando `list_buses`
    # — el mayor ahorro de latencia percibida. 1 SELECT de ~pocas filas (~10ms)
    # vs ~1-2s de una llamada extra al LLM. En la web no se inyecta (sigue
    # igual). Ver services/agent._fleet_context.
    fleet_context = (
        await _fleet_context(db, current_user_id) if quick_mode else ""
    )

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": agent_prompt(
                today,
                user_name=user_name,
                slides_mode=slides_mode,
                quick_mode=quick_mode,
                fleet_context=fleet_context,
            ),
        },
        *_history_to_openai_msgs(history),
        {"role": "user", "content": instruction},
    ]

    out = AgentResult(final_text="")

    # En quick_mode usamos OpenAI gpt-5-mini con reasoning_effort="minimal"
    # — la combinación más rápida del catálogo de OpenAI para tool calling.
    # GPT-5-mini con minimal-reasoning responde en ~400-700ms y mantiene la
    # calidad de tool selection. Ideal para el asistente rápido por voz.
    # La web sigue con DeepSeek (más barato, suficiente para chat largo).
    if quick_mode:
        client = openai_client()
        agent_model = "gpt-5-mini"
        # Subimos a "medium" — con "low" el modelo SEGUÍA generando tablas
        # markdown y listas leídas como inventario. Con "medium" gpt-5-mini
        # tiene espacio para internalizar las reglas de redacción humana
        # (frases con "tuviste", encadenadas con "y/también") antes de
        # responder. ~300-500ms más de latencia pero respuestas mucho más
        # naturales — vale la pena para el modo "llamada con Sia".
        agent_reasoning: str | None = "medium"
    else:
        client = deepseek_client()
        agent_model = None  # usa el default del cliente DeepSeek
        agent_reasoning = None

    for iteration in range(MAX_ITERATIONS):
        try:
            response = await client.chat(
                messages=messages,
                tools=TOOLS,
                temperature=0.2,
                model=agent_model,
                reasoning_effort=agent_reasoning,
            )
        except LLMError as exc:
            out.final_text = f"Tuve un problema técnico llamando al motor: {exc}"
            return out

        usage = response.get("usage") or {}
        out.tokens_prompt += int(usage.get("prompt_tokens") or 0)
        out.tokens_completion += int(usage.get("completion_tokens") or 0)

        assistant_msg = response["choices"][0]["message"]
        out.raw_assistant_messages.append(assistant_msg)

        tool_calls = assistant_msg.get("tool_calls") or []
        content = assistant_msg.get("content")

        # Agregar el mensaje del assistant al historial para el próximo turno
        messages.append({
            "role": "assistant",
            "content": content,
            "tool_calls": tool_calls if tool_calls else None,
        })

        if not tool_calls:
            # No hay tools que ejecutar → este es el mensaje final
            out.final_text = (content or "").strip() or "Listo."
            return out

        # Ejecutar todos los tool_calls de esta ronda
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            raw_args = fn.get("arguments", "{}")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
            except json.JSONDecodeError:
                args = {}

            # En quick_mode, las tools mutating corren en dry_run → preview
            # sin tocar la BD. El cliente luego llama POST /api/voice/confirm
            # para ejecutar la tool real con los mismos args.
            result = await execute_tool(
                name, args, db, user_id=current_user_id, dry_run=quick_mode,
            )
            out.tool_calls.append(ToolCallRecord(name=name, args=args, result=result))

            if on_tool_call is not None:
                try:
                    await on_tool_call(name, args, result)
                except Exception:
                    pass  # nunca rompemos el agente por un callback

            messages.append({
                "role": "tool",
                "tool_call_id": tc.get("id", ""),
                "content": json.dumps(result, ensure_ascii=False, default=str),
            })

    # Si caemos acá es porque agotamos MAX_ITERATIONS. En vez de tirar un
    # error genérico, intentamos rescatar el último contenido útil que el
    # LLM nos haya generado en sus mensajes — frecuentemente la última
    # respuesta ya tiene info parcial valiosa.
    last_useful = next(
        (
            (msg.get("content") or "").strip()
            for msg in reversed(out.raw_assistant_messages)
            if (msg.get("content") or "").strip()
        ),
        "",
    )
    if last_useful:
        out.final_text = last_useful
    else:
        out.final_text = (
            "Tu pedido es muy complejo y me quedé sin pasos para completarlo. "
            "¿Podemos dividirlo en partes más chicas?"
        )
    return out


async def _fleet_context(db: AsyncSession, user_id: UUID | None) -> str:
    """Bloque autoritativo con la FLOTA REAL del usuario para inyectar en el
    prompt del agente (quick_mode). Trae alias + bus_id + placa frescos de la
    BD; así el modelo resuelve el bus sin llamar `list_buses`.

    Dato real y actual (no ejemplos hardcodeados), por eso es seguro afirmar
    que "son TODOS los buses". Si no hay user o no hay buses, devuelve "".
    """
    if user_id is None:
        return ""
    rows = list(
        (
            await db.execute(
                select(Bus).where(Bus.user_id == user_id).order_by(Bus.id)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return ""
    lines = [
        f'- alias "{b.alias}" → bus_id {b.id}'
        + (f", placa {b.placa}" if getattr(b, "placa", None) else "")
        for b in rows
    ]
    return (
        "FLOTA ACTUAL DEL USUARIO (dato REAL y actualizado a ESTA consulta; "
        "son TODOS los buses que tiene, no hay otros):\n"
        + "\n".join(lines)
        + "\nUsá estos alias/bus_id DIRECTAMENTE para resolver el bus — NO "
        "llames `list_buses` salvo que necesites otro campo (modelo, tarifa). "
        "Si el usuario menciona un bus que NO figura en esta lista, NO lo "
        "inventes ni afirmes tajante que no existe: confirmá el alias con él "
        "(el reconocimiento de voz suele deformar los nombres)."
    )


def _history_to_openai_msgs(history: list[Message]) -> list[dict[str, Any]]:
    """Convierte historial persistido a formato OpenAI chat para el agente.

    IMPORTANTE: solo incluimos mensajes `user` y `assistant` con texto. Los
    `tool_calls` que guardamos en BD están en nuestro formato custom (visual
    para el frontend), no en el formato oficial de OpenAI tool calling — por
    eso NO se los pasamos al LLM. El asistente ya internalizó esa información
    en el `content` de su respuesta final.
    """
    msgs: list[dict[str, Any]] = []
    for m in history[-MAX_HISTORY_MESSAGES:]:
        if m.role not in (MessageRole.USER, MessageRole.ASSISTANT):
            continue
        if not m.content:
            continue
        msgs.append({"role": m.role.value, "content": m.content})
    return msgs

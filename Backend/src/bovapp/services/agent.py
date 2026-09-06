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
from datetime import date, timedelta
from typing import Any, Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import Bus, Message, MessageRole
from bovapp.services.llm_clients import LLMError, deepseek_client, openai_client
from bovapp.services.prompts import agent_prompt
from bovapp.services.tool_executor import _DRY_RUN_AWARE_TOOLS, execute_tool
from bovapp.services.tool_schemas import TOOLS

MAX_ITERATIONS = 12  # safety: tope de rondas tool-call → ejecutar → re-llamar.
# Histórico: era 6. Lo subimos a 12 porque consultas complejas (varios
# buses + cálculos + verificación de datos) legítimamente necesitan más
# rondas. 12 sigue siendo un fusible de seguridad razonable.
MAX_HISTORY_MESSAGES = 30  # cuántos mensajes pasados meter como contexto

# Tools que el asistente por VOZ (quick_mode) realmente necesita. Del set
# completo (~24 tools) recortamos:
#  (a) `list_buses` — la flota va INYECTADA en el prompt (Paso 1), así que
#      tenerla disponible solo hacía que el modelo gastara un round-trip extra
#      llamándola ANTES de registrar. Sacarla lo fuerza a resolver el bus con
#      la flota inyectada → 1 sola llamada.
#  (b) las tools PESADAS de reportes/slides/facturas/documentos-largos, que no
#      se usan por comando de voz y tienen schemas enormes (más input = más
#      lento). El flujo de facturas del cel va por su propia UI, no por acá.
# Menos tools = menos input que procesar y selección más rápida y certera.
_QUICK_MODE_TOOL_NAMES = frozenset({
    "register_expense", "register_extra_income", "mark_day", "change_tarifa",
    "set_day_note", "set_month_note",
    "delete_expense", "delete_extra_income",
    "query_calendar", "query_dashboard", "query_projection",
    "list_documents", "find_expiring_documents",
})
_QUICK_MODE_TOOLS = [
    t for t in TOOLS
    if t.get("function", {}).get("name") in _QUICK_MODE_TOOL_NAMES
]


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
        # reasoning_effort en quick_mode = "minimal" (la config MÁS rápida).
        # Medido en prod: con "low"/"medium" gpt-5-mini "piensa" ~9s antes de
        # responder (el 98% de la latencia del asistente por voz). Con
        # "minimal" responde en ~0.4-1s. Antes se usaba "medium"/"low" para
        # que el modelo REDACTARA prosa natural, pero desde el corto-circuito
        # del Paso 2 las ESCRITURAS ya NO usan la prosa del LLM (sintetizamos
        # la confirmación de forma determinista) y las LECTURAS pasan por
        # `humanize_for_voice` que limpia el markdown. Sin esa necesidad, el
        # reasoning solo agregaba latencia. La flota va inyectada (Paso 1) así
        # que el tool-calling sigue acertando sin necesidad de "pensar".
        agent_reasoning: str | None = "minimal"
    else:
        client = deepseek_client()
        agent_model = None  # usa el default del cliente DeepSeek
        agent_reasoning = None

    # En voz usamos el set recortado de tools (sin list_buses ni las pesadas
    # de reportes/facturas) → menos input y sin el round-trip de list_buses.
    active_tools = _QUICK_MODE_TOOLS if quick_mode else TOOLS

    for iteration in range(MAX_ITERATIONS):
        # En voz FORZAMOS que la primera llamada use una tool
        # (tool_choice="required"): garantiza que un comando ("anota X…")
        # SIEMPRE ejecute la tool y muestre la card, en vez de que el modelo
        # "narre" la acción ("voy a registrar…") sin actuar — bug crítico: la
        # card NO aparecía. En las rondas siguientes volvemos a "auto" para
        # que pueda cerrar con texto (respuestas de preguntas / aclaraciones).
        turn_tool_choice = "required" if (quick_mode and iteration == 0) else None
        try:
            response = await client.chat(
                messages=messages,
                tools=active_tools,
                tool_choice=turn_tool_choice,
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
        round_records: list[ToolCallRecord] = []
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
            rec = ToolCallRecord(name=name, args=args, result=result)
            out.tool_calls.append(rec)
            round_records.append(rec)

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

        # ── quick_mode: corto-circuito tras el primer dry_run ──────────────
        # Si esta ronda fue SOLO tools mutating en dry_run y TODAS armaron su
        # preview OK (la card ya está lista), NO gastamos otro round-trip
        # pidiéndole al LLM que redacte la confirmación: la sintetizamos acá
        # de forma determinista y devolvemos. Así el cuadro aparece tras 1
        # sola llamada al modelo en vez de 2. Los READ (consultas con datos
        # reales) o los dry_run que fallaron NO entran acá: siguen el loop
        # normal para que el modelo razone o pida aclaración.
        if quick_mode and _is_confirmable_round(round_records):
            out.final_text = _synthesize_quick_confirmation(round_records, today)
            return out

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
        + "\nUsa estos alias/bus_id DIRECTAMENTE para resolver el bus — NO "
        "llames `list_buses` salvo que necesites otro campo (modelo, tarifa). "
        "Si el usuario menciona un bus que NO figura en esta lista, NO lo "
        "inventes ni afirmes tajante que no existe: confirma el alias con él "
        "(el reconocimiento de voz suele deformar los nombres)."
    )


# ─────────── Síntesis determinista de la confirmación (quick_mode) ───────────
# Etiquetas legibles de categorías cuyo `value` con "_" no se lee natural.
_CAT_LABELS = {
    "adelanto_sueldo": "adelanto de sueldo",
    "soat_seguro": "SOAT/seguro",
}
_MESES_ES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def _is_confirmable_round(records: list[ToolCallRecord]) -> bool:
    """True si la ronda fue SOLO tools mutating dry_run con preview OK.

    En ese caso podemos sintetizar la confirmación sin re-llamar al LLM. Si
    hay un READ mezclado, o algún dry_run devolvió error / sin preview,
    devolvemos False para que el loop siga (el modelo razona el read o pide
    aclaración — ej. bus ambiguo).
    """
    if not records:
        return False
    for r in records:
        if r.name not in _DRY_RUN_AWARE_TOOLS:
            return False
        if "error" in r.result or not r.result.get("preview"):
            return False
    return True


def _synthesize_quick_confirmation(
    records: list[ToolCallRecord], today: date
) -> str:
    """Arma la línea de confirmación (determinista) para el cuadro de voz.

    Reemplaza el round-trip en que el LLM redactaba el texto final. La card
    visual se arma igual desde `tool_calls`; esto es solo la frase hablada.
    """
    clauses = [c for c in (_confirmation_clause(r, today) for r in records) if c]
    if not clauses:
        return "Listo. Toca Listo para guardar."
    return f"{' '.join(clauses)} Toca Listo para guardar."


def _confirmation_clause(r: ToolCallRecord, today: date) -> str:
    res = r.result
    if r.name == "register_expense":
        cat_raw = str(res.get("categoria", ""))
        cat = _CAT_LABELS.get(cat_raw, cat_raw.replace("_", " "))
        return f"Registré S/ {res.get('monto', '')} en {cat}{_bus_destino(res)}."
    if r.name == "register_extra_income":
        alias = res.get("bus_alias", "")
        desc = (res.get("descripcion") or "").strip()
        bus_part = f" para el {alias}" if alias else ""
        desc_part = f": {desc}" if desc else ""
        return (
            f"Anoté un ingreso extra de S/ {res.get('monto', '')}"
            f"{bus_part}{desc_part}."
        )
    if r.name == "mark_day":
        alias = res.get("bus_alias", "")
        estado = "trabajado" if res.get("trabajado") else "no trabajado"
        bus_part = f" el {alias}" if alias else ""
        return f"Marqué{bus_part} como {estado} {_spoken_date(res.get('fecha', ''), today)}."
    if r.name == "change_tarifa":
        alias = res.get("bus_alias", "")
        bus_part = f" del {alias}" if alias else ""
        return f"Dejé la tarifa{bus_part} en S/ {res.get('nueva_tarifa', '')}."
    return ""


def _bus_destino(res: dict[str, Any]) -> str:
    """Fragmento de destino de un gasto según alias/scope."""
    alias = res.get("bus_alias")
    if alias:
        return f" para el {alias}"
    scope = res.get("scope")
    n = len(res.get("buses") or [])
    if scope == "todos_los_buses":
        return " para toda la flota"
    if scope == "varios_buses":
        return f" repartido entre {n} buses" if n else " repartido entre varios buses"
    if scope == "extracurricular":
        return " como gasto general"
    return ""


def _spoken_date(iso: str, today: date) -> str:
    """ISO → forma hablada corta: 'hoy' / 'ayer' / 'el 5 de agosto'."""
    try:
        d = date.fromisoformat(iso)
    except (ValueError, TypeError):
        return iso or ""
    if d == today:
        return "hoy"
    if d == today - timedelta(days=1):
        return "ayer"
    return f"el {d.day} de {_MESES_ES[d.month]}"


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

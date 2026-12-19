"""Agente ejecutor: loop DeepSeek + tool calling.

Recibe la `instruction` (del intent classifier) y el contexto histórico de la
conversación. Llama a DeepSeek en un loop:
  - LLM genera mensaje → puede ser texto final, o pedir tool_calls
  - Si hay tool_calls, los ejecutamos y agregamos los resultados al historial
  - Re-llamamos al LLM con el historial actualizado
  - Hasta que el LLM devuelve solo texto (sin tool_calls)
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.config import get_settings
from bovapp.models import Bus, Message, MessageRole
from bovapp.services.llm_clients import LLMError, deepseek_client, openai_client
from bovapp.services.prompts import agent_prompt
from bovapp.services.quick_completeness import (
    MoneyMention,
    consume_mention,
    covered_values,
    drop_fare_mentions,
    extract_money_mentions,
    format_soles,
    missing_mentions,
    should_skip_check,
)
from bovapp.services.tool_executor import _DRY_RUN_AWARE_TOOLS, execute_tool
from bovapp.services.tool_schemas import TOOLS

logger = logging.getLogger(__name__)

MAX_ITERATIONS = 12  # safety: tope de rondas tool-call → ejecutar → re-llamar.

# ── Verificación de completitud por voz (ver services/quick_completeness) ──
# Tope de la ronda de recuperación: normalmente tarda ~0.5-1.5s; si se cuelga
# NO dejamos al usuario esperando — devolvemos lo que ya había + aviso visible.
_RECOVERY_TIMEOUT_S = 6.0
# Tools que la ronda de recuperación puede ejecutar (en dry_run). Se filtra
# ANTES de ejecutar: `delete_*` y `set_*_note` NO son dry-run-aware y correrían
# de verdad, así que acá nunca se ejecutan.
_RECOVERABLE_TOOLS = frozenset({"register_expense", "register_extra_income", "change_tarifa"})
assert _RECOVERABLE_TOOLS <= _DRY_RUN_AWARE_TOOLS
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
    # Modelo que respondió (solo voz): el configurado o el de respaldo.
    model_used: str = ""


# ─────────── LLM de la voz con respaldo ───────────
# Tras un error DEFINITIVO del modelo principal (modelo retirado, parámetro no
# admitido, clave o saldo), la voz lo salta durante este tiempo y va directo al
# respaldo: así no suma ~1 s de llamada fallida a cada turno mientras dure.
_PAUSA_PRINCIPAL_S = 600.0
_principal_en_pausa_hasta = 0.0
_HTTP_4XX_RE = re.compile(r"respondió HTTP 4\d\d")


def _es_error_definitivo(exc: Exception) -> bool:
    """Un 4xx que sobrevivió a los reintentos del cliente: repetir no sirve."""
    return bool(_HTTP_4XX_RE.search(str(exc)))


class _ClienteVoz:
    """LLM del asistente rápido por voz, con respaldo en otro proveedor.

    Llama al modelo de voz configurado (`openai_voice_model`). Si falla, repite
    la MISMA llamada con el respaldo (`voice_fallback_model`, en DeepSeek) y lo
    registra como ERROR para que se note en los logs. Ignora `model` y
    `reasoning_effort` del llamador: los decide la configuración.
    """

    def __init__(self, out: AgentResult) -> None:
        s = get_settings()
        self._out = out
        self.modelo = s.openai_voice_model
        self.esfuerzo = s.openai_voice_reasoning_effort
        self.respaldo = s.voice_fallback_model

    async def chat(
        self,
        *,
        model: str | None = None,
        reasoning_effort: str | None = None,
        **kw: Any,
    ) -> dict[str, Any]:
        global _principal_en_pausa_hasta
        if not self.respaldo or time.monotonic() >= _principal_en_pausa_hasta:
            try:
                response = await openai_client().chat(
                    model=self.modelo, reasoning_effort=self.esfuerzo, **kw
                )
                self._out.model_used = self.modelo
                return response
            except LLMError as exc:
                if not self.respaldo:
                    raise
                if _es_error_definitivo(exc):
                    _principal_en_pausa_hasta = time.monotonic() + _PAUSA_PRINCIPAL_S
                logger.error(
                    "voz: falló el modelo %s (%s); respondo con el respaldo %s. "
                    "Si el error dice que el modelo no existe o fue retirado, "
                    "cambia OPENAI_VOICE_MODEL.",
                    self.modelo, exc, self.respaldo,
                )
        response = await deepseek_client().chat(
            model=self.respaldo, reasoning_effort="", **kw
        )
        self._out.model_used = self.respaldo
        return response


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
    `quick_mode`: si True, usa el modelo de voz configurado
    (`openai_voice_model`, con respaldo en DeepSeek) en lugar de DeepSeek
    con razonamiento. Pensado para el asistente rápido por voz de la app
    móvil. La web sigue usando DeepSeek.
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

    # En quick_mode usamos un modelo rápido de OpenAI SIN razonamiento: las
    # escrituras ya no usan la prosa del LLM (la confirmación se sintetiza de
    # forma determinista) y la flota va inyectada en el prompt, así que
    # "pensar" solo agregaba latencia (con reasoning bajo el modelo tardaba
    # ~9 s). El modelo y el respaldo salen de la configuración (_ClienteVoz):
    # antes estaba fijo `gpt-5-mini` y, cuando OpenAI lo retiró (11/12/2026),
    # la voz quedó caída. La web sigue con DeepSeek.
    if quick_mode:
        client: Any = _ClienteVoz(out)
        agent_model = None  # lo decide _ClienteVoz
        agent_reasoning: str | None = None
    else:
        client = deepseek_client()
        agent_model = None  # usa el default del cliente DeepSeek
        agent_reasoning = None

    # En voz usamos el set recortado de tools (sin list_buses ni las pesadas
    # de reportes/facturas) → menos input y sin el round-trip de list_buses.
    active_tools = _QUICK_MODE_TOOLS if quick_mode else TOOLS

    # Ronda en la que se generó cada registro (id(rec) → iteración). Sirve para
    # deduplicar en voz cuando el modelo re-emite en una ronda posterior el
    # mismo preview que ya había armado (ver _finalize_quick_mutations).
    record_round: dict[int, int] = {}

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
            logger.warning("agente: falló el LLM (quick_mode=%s): %s", quick_mode, exc)
            if quick_mode:
                # En voz esto se LEE en voz alta: nunca el error crudo del
                # proveedor (suele ser JSON en inglés). Las cards que ya
                # salieron se conservan.
                muts = _finalize_quick_mutations(out, record_round)
                out.final_text = (
                    _synthesize_quick_confirmation(
                        muts, today,
                        note="Tuve un problema técnico; si falta algo, repítemelo.",
                    )
                    if muts
                    else "Tuve un problema técnico. Inténtalo de nuevo en un momento."
                )
                return out
            # Nunca el error crudo del proveedor (JSON en inglés, ids): lo ve el
            # usuario en el chat (web y Android). El detalle queda en el log.
            out.final_text = _friendly_llm_error(exc)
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
            text = (content or "").strip() or "Listo."
            if quick_mode:
                # Cierre con prosa del modelo (aclaración, consulta…): igual
                # limpiamos las cards y, si quedó un monto dicho sin registrar,
                # lo AVISAMOS en vez de perderlo callado.
                final_muts = _finalize_quick_mutations(out, record_round)
                missing = _find_missing(instruction, final_muts)
                if missing:
                    text = f"{text} {_missing_note(missing)}"
            out.final_text = text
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
            record_round[id(rec)] = iteration

            # En voz NO avisamos al cliente de previews que fallaron: Android
            # los convertiría en una card que luego da 422 en /voice/confirm
            # (y si el mensaje final no trae tool_calls, se quedaría con la
            # card rota de este frame suelto). El modelo explica el problema
            # en su texto.
            skip_frame = quick_mode and _is_failed_preview(name, result)
            if on_tool_call is not None and not skip_frame:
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
        if quick_mode:
            logger.info(
                "quick_mode ronda=%d tools=%s",
                iteration,
                [f"{r.name}:{r.result.get('monto', r.result.get('nueva_tarifa', '-'))}"
                 + (":ERR" if _is_failed_preview(r.name, r.result) else "")
                 for r in round_records],
            )
        if quick_mode and _is_confirmable_round(round_records):
            # Antes devolvíamos YA con lo de esta ronda. Pero el modelo puede
            # emitir menos tool calls que ítems dijo el usuario ("500 de
            # combustible y 62 de peajes" → solo el 500) y el resto se perdía
            # en silencio (bug 2026-09-27). Ahora verificamos completitud:
            # como mucho UNA ronda extra, y solo si de verdad falta algo.
            out.final_text = await _complete_quick_turn(
                out=out,
                record_round=record_round,
                instruction=instruction,
                today=today,
                client=client,
                messages=messages,
                active_tools=active_tools,
                agent_model=agent_model,
                agent_reasoning=agent_reasoning,
                db=db,
                current_user_id=current_user_id,
                on_tool_call=on_tool_call,
                question=_model_question(content),
            )
            return out

    # Si caemos acá es porque agotamos MAX_ITERATIONS. En vez de tirar un
    # error genérico, intentamos rescatar el último contenido útil que el
    # LLM nos haya generado en sus mensajes — frecuentemente la última
    # respuesta ya tiene info parcial valiosa.
    if quick_mode:
        _finalize_quick_mutations(out, record_round)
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
    records: list[ToolCallRecord], today: date, *, note: str = ""
) -> str:
    """Arma la línea de confirmación (determinista) para el cuadro de voz.

    Reemplaza el round-trip en que el LLM redactaba el texto final. La card
    visual se arma igual desde `tool_calls`; esto es solo la frase hablada.
    Se arma con el MISMO conjunto final de registros que ve el cliente, así el
    texto y las cards siempre coinciden. `note`: aviso opcional (monto dicho
    que no se pudo registrar) que va antes del cierre.
    """
    clauses = [c for c in (_confirmation_clause(r, today) for r in records) if c]
    parts = [" ".join(clauses) if clauses else "Listo."]
    if note:
        parts.append(note)
    parts.append("Toca Listo para guardar.")
    return " ".join(parts)


# ─────────── Verificación de completitud (quick_mode / voz) ───────────

def _is_failed_preview(name: str, result: dict[str, Any]) -> bool:
    """Una tool mutating de voz cuyo dry_run falló (error o sin preview)."""
    return name in _DRY_RUN_AWARE_TOOLS and (
        not isinstance(result, dict) or "error" in result or not result.get("preview")
    )


def _mutation_key(rec: ToolCallRecord) -> tuple[Any, ...]:
    """Clave normalizada de un preview para detectar re-emisiones idénticas."""
    res = rec.result
    amount = res.get("nueva_tarifa") if rec.name == "change_tarifa" else res.get("monto")
    try:
        amount_key = f"{Decimal(str(amount)):.2f}" if amount is not None else ""
    except (InvalidOperation, ValueError):
        amount_key = str(amount)
    return (
        rec.name, res.get("bus_id"), res.get("scope"), amount_key,
        res.get("categoria"), res.get("fecha"), res.get("trabajado"),
        res.get("vigente_desde"),
    )


def _finalize_quick_mutations(
    out: AgentResult, record_round: dict[int, int]
) -> list[ToolCallRecord]:
    """Deja en `out.tool_calls` SOLO lo que el cliente debe mostrar y confirmar.

    - Quita los previews que fallaron: Android los pintaba como card y el
      /voice/confirm devolvía 422, cortando la confirmación a medias.
    - Si el modelo re-emite en una ronda POSTERIOR un preview idéntico al de
      una ronda anterior, queda solo el más reciente (antes salían 2 cards y se
      guardaba 2 veces). Es uno-a-uno y por ronda: dos ítems idénticos en la
      MISMA ronda ("10 de cochera y 10 de cochera") se respetan.
    Las lecturas y demás tools no se tocan. Devuelve los previews OK finales.
    """
    drop: set[int] = set()
    kept: list[tuple[int, tuple[Any, ...], ToolCallRecord]] = []
    for rec in out.tool_calls:
        if rec.name not in _DRY_RUN_AWARE_TOOLS:
            continue
        if _is_failed_preview(rec.name, rec.result):
            drop.add(id(rec))
            continue
        rnd = record_round.get(id(rec), 0)
        key = _mutation_key(rec)
        for i, (prev_rnd, prev_key, prev_rec) in enumerate(kept):
            if prev_key == key and prev_rnd < rnd:
                drop.add(id(prev_rec))
                del kept[i]
                break
        kept.append((rnd, key, rec))
    if drop:
        out.tool_calls = [r for r in out.tool_calls if id(r) not in drop]
    return [rec for _, _, rec in kept]


def _find_missing(
    instruction: str, final_muts: list[ToolCallRecord]
) -> list[MoneyMention]:
    """Montos que el usuario DIJO y que ningún preview OK cubre."""
    if not final_muts or should_skip_check(instruction):
        return []
    mentions = extract_money_mentions(instruction)
    # La tarifa de un día trabajado no es un monto "sin registrar".
    mentions = drop_fare_mentions(mentions, ((r.name, r.result) for r in final_muts))
    if not mentions:
        return []
    missing = missing_mentions(
        mentions, covered_values((r.name, r.result) for r in final_muts)
    )
    if missing:
        logger.info(
            "quick_mode completitud: dijo=%s registrado=%s faltan=%s",
            [str(m.value) for m in mentions],
            [str(v) for v, _ in covered_values((r.name, r.result) for r in final_muts)],
            [str(m.value) for m in missing],
        )
    return missing


_HTTP_STATUS_RE = re.compile(r"respondió HTTP (\d{3})")


def _friendly_llm_error(exc: Exception) -> str:
    """Mensaje claro para el usuario cuando falla el motor de IA."""
    msg = str(exc)
    if "timeout" in msg.lower():
        return "Sia tardó demasiado en responder. Inténtalo de nuevo en un momento."
    if msg.startswith("Error de red"):
        return "No pude conectarme con el motor de Sia. Revisa tu conexión e inténtalo de nuevo."
    m = _HTTP_STATUS_RE.search(msg)
    code = int(m.group(1)) if m else 0
    if code in (401, 403):
        return "Sia no está disponible por un problema de configuración del servidor. Avísale al administrador."
    if code == 429:
        return "Sia está con mucha demanda. Inténtalo de nuevo en un minuto."
    if code >= 500:
        return "El motor de Sia no está disponible ahora. Inténtalo de nuevo en unos minutos."
    if code == 400:
        return "No pude procesar este mensaje. Intenta decirlo de otra forma."
    return "Tuve un problema técnico y no pude responder. Inténtalo de nuevo en un momento."


def _missing_note(missing: list[MoneyMention]) -> str:
    vals = [format_soles(m.value) for m in missing]
    montos = vals[0] if len(vals) == 1 else f"{', '.join(vals[:-1])} y {vals[-1]}"
    lo = "lo" if len(vals) == 1 else "los"
    return (
        f"Ojo: mencionaste {montos} y no {lo} anoté aparte; "
        "si era otro gasto, dímelo con su rubro."
    )


def _short_desc(rec: ToolCallRecord) -> str:
    """Descripción corta de un preview para la instrucción de recuperación."""
    res = rec.result
    alias = res.get("bus_alias") or res.get("scope") or "sin bus"
    try:
        if rec.name == "register_expense":
            return f"{format_soles(Decimal(str(res.get('monto'))))} de {res.get('categoria')} ({alias})"
        if rec.name == "register_extra_income":
            return f"ingreso de {format_soles(Decimal(str(res.get('monto'))))} ({alias})"
        if rec.name == "change_tarifa":
            return f"tarifa de {format_soles(Decimal(str(res.get('nueva_tarifa'))))} ({alias})"
    except (InvalidOperation, ValueError):
        pass
    if rec.name == "mark_day":
        estado = "trabajado" if res.get("trabajado") else "no trabajado"
        tarifa = ""
        if res.get("trabajado") and res.get("monto") is not None:
            try:
                tarifa = f", tarifa {format_soles(Decimal(str(res.get('monto'))))}"
            except (InvalidOperation, ValueError):
                tarifa = ""
        return f"día {res.get('fecha')} {estado}{tarifa} ({alias})"
    return rec.name


def _recovery_nudge(missing: list[MoneyMention], final_muts: list[ToolCallRecord]) -> str:
    faltan = "\n".join(f"- {format_soles(m.value)} («{m.snippet}»)" for m in missing)
    ya = "; ".join(_short_desc(r) for r in final_muts) or "nada"
    return (
        "VERIFICACIÓN AUTOMÁTICA (no es un mensaje del usuario). En su comando el "
        "usuario mencionó estos montos que TODAVÍA NO registraste:\n"
        f"{faltan}\n"
        f"Ya registraste (NO los repitas): {ya}.\n"
        "Llama AHORA register_expense (o register_extra_income si es un ingreso, o "
        "change_tarifa si es una tarifa) para CADA monto faltante, todas en esta "
        "misma respuesta. Si el ítem no nombra un bus y es un gasto del bus "
        "(combustible, peaje, cochera, lavado, llantas, repuestos, mantenimiento), "
        "usa el bus que el usuario nombró en el comando; si es un gasto "
        "administrativo (contador, almuerzo, trámites), va como extracurricular. "
        "Usa la misma fecha que los ítems ya registrados. Si el monto es lo que "
        "pagaron por el día de trabajo del bus, usa change_tarifa solo para esa "
        "fecha, NO un ingreso extra. Si alguno de esos números NO es un gasto o "
        "ingreso nuevo (una corrección, un monto repetido, un precio por unidad o "
        "un total), NO llames ninguna tool por él."
    )


async def _recover_missing_items(
    *,
    client: Any,
    messages: list[dict[str, Any]],
    active_tools: list[dict[str, Any]],
    agent_model: str | None,
    agent_reasoning: str | None,
    missing: list[MoneyMention],
    final_muts: list[ToolCallRecord],
    db: AsyncSession,
    current_user_id: UUID | None,
    on_tool_call: OnToolCall,
    out: AgentResult,
) -> tuple[list[ToolCallRecord], list[MoneyMention]]:
    """UNA ronda extra para registrar los montos faltantes.

    Garantías:
      - tool_choice="auto": si el "faltante" era un falso positivo (corrección,
        precio por unidad…), el modelo puede no llamar nada — no forzamos a
        inventar un gasto.
      - Solo se ejecutan tools de `_RECOVERABLE_TOOLS`, SIEMPRE en dry_run y
        filtradas ANTES de ejecutar (nunca un delete ni una nota real).
      - Solo se acepta un preview OK que cubra un monto que todavía falta:
        re-emitir el S/ 500 ya registrado o inventar un monto se descarta.
      - Timeout + atrapa todo: si algo falla, el turno sigue con lo que ya
        había (la card del S/ 500 NO se pierde) y se avisa lo faltante.
    """
    try:
        response = await asyncio.wait_for(
            client.chat(
                messages=[
                    *messages,
                    {"role": "system", "content": _recovery_nudge(missing, final_muts)},
                ],
                tools=active_tools,
                tool_choice="auto",
                temperature=0.2,
                model=agent_model,
                reasoning_effort=agent_reasoning,
            ),
            timeout=_RECOVERY_TIMEOUT_S,
        )
    except Exception as exc:  # noqa: BLE001 — timeout, LLMError, lo que sea
        logger.warning(
            "quick_mode recuperación falló (%s): %s", type(exc).__name__, exc
        )
        return [], missing

    usage = response.get("usage") or {}
    out.tokens_prompt += int(usage.get("prompt_tokens") or 0)
    out.tokens_completion += int(usage.get("completion_tokens") or 0)
    try:
        tool_calls = response["choices"][0]["message"].get("tool_calls") or []
    except (KeyError, IndexError, TypeError, AttributeError):
        return [], missing

    pending = list(missing)
    recovered: list[ToolCallRecord] = []
    for tc in tool_calls:
        if not pending:
            break
        fn = (tc or {}).get("function") or {}
        name = fn.get("name", "")
        if name not in _RECOVERABLE_TOOLS:
            continue  # filtro ANTES de ejecutar
        raw_args = fn.get("arguments", "{}")
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
        except json.JSONDecodeError:
            continue
        if not isinstance(args, dict):
            continue
        result = await execute_tool(
            name, args, db, user_id=current_user_id, dry_run=True,
        )
        if _is_failed_preview(name, result):
            continue
        idx = consume_mention(pending, name, result)
        if idx is None:
            continue  # repitió algo ya registrado o trajo un monto que nadie dijo
        pending.pop(idx)
        rec = ToolCallRecord(name=name, args=args, result=result)
        recovered.append(rec)
        if on_tool_call is not None:
            try:
                await on_tool_call(name, args, result)
            except Exception:  # noqa: BLE001
                pass
    return recovered, pending


async def _complete_quick_turn(
    *,
    out: AgentResult,
    record_round: dict[int, int],
    instruction: str,
    today: date,
    client: Any,
    messages: list[dict[str, Any]],
    active_tools: list[dict[str, Any]],
    agent_model: str | None,
    agent_reasoning: str | None,
    db: AsyncSession,
    current_user_id: UUID | None,
    on_tool_call: OnToolCall,
    question: str = "",
) -> str:
    """Cierre del turno de voz: limpia, verifica completitud, recupera (máx.
    1 ronda, solo si falta algo) y sintetiza el texto con el conjunto final.
    `question`: pregunta que el modelo hizo junto con las tools (ej. el monto
    que faltó); sin esto el corto-circuito la descartaba y nunca se hacía.

    Camino común (no falta nada) = cero llamadas extra al LLM, igual que antes.
    """
    final_muts = _finalize_quick_mutations(out, record_round)
    missing = _find_missing(instruction, final_muts)
    if missing:
        started = time.monotonic()
        recovered, still_missing = await _recover_missing_items(
            client=client,
            messages=messages,
            active_tools=active_tools,
            agent_model=agent_model,
            agent_reasoning=agent_reasoning,
            missing=missing,
            final_muts=final_muts,
            db=db,
            current_user_id=current_user_id,
            on_tool_call=on_tool_call,
            out=out,
        )
        logger.info(
            "quick_mode recuperación: faltaban=%s recuperados=%s siguen=%s (%dms)",
            [str(m.value) for m in missing],
            [r.result.get("monto", r.result.get("nueva_tarifa")) for r in recovered],
            [str(m.value) for m in still_missing],
            int((time.monotonic() - started) * 1000),
        )
        out.tool_calls.extend(recovered)
        final_muts.extend(recovered)
        missing = still_missing
    note = " ".join(x for x in (question, _missing_note(missing) if missing else "") if x)
    return _synthesize_quick_confirmation(final_muts, today, note=note)


_AMOUNT_QUESTION_RE = re.compile(r"cu[aá]nto|monto|precio|cost", re.IGNORECASE)


def _model_question(content: str | None) -> str:
    """La(s) pregunta(s) por un MONTO del texto del modelo ("¿Cuánto fue el
    peaje?"), sin el resto (que repetiría lo que ya dice la confirmación).
    Solo las de monto (la única pregunta permitida en voz): un "¿Quieres que
    lo registre?" que se le escape al modelo no se lee."""
    text = (content or "").strip()
    if "?" not in text:
        return ""
    questions = re.findall(r"¿[^¿?]*\?", text)
    if not questions:
        # Sin "¿" de apertura: las oraciones que terminan en "?".
        questions = [
            p for p in re.split(r"(?<=[.!?])\s+", text) if p.strip().endswith("?")
        ]
    return " ".join(
        q.strip() for q in questions if _AMOUNT_QUESTION_RE.search(q)
    )


def _soles(value: Any) -> str:
    """"S/ 500" / "S/ 62.50" / "S/ 1,500" (no "S/ 500.0", que salía del float
    del preview). El TTS lee igual cualquiera de las dos formas."""
    try:
        return format_soles(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        return f"S/ {value if value is not None else ''}".strip()


def _confirmation_clause(r: ToolCallRecord, today: date) -> str:
    res = r.result
    if r.name == "register_expense":
        cat_raw = str(res.get("categoria", ""))
        cat = _CAT_LABELS.get(cat_raw, cat_raw.replace("_", " "))
        return f"Registré {_soles(res.get('monto'))} en {cat}{_bus_destino(res)}."
    if r.name == "register_extra_income":
        alias = res.get("bus_alias", "")
        desc = (res.get("descripcion") or "").strip()
        bus_part = f" para el {alias}" if alias else ""
        desc_part = f": {desc}" if desc else ""
        return (
            f"Anoté un ingreso extra de {_soles(res.get('monto'))}"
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
        return f"Dejé la tarifa{bus_part} en {_soles(res.get('nueva_tarifa'))}."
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

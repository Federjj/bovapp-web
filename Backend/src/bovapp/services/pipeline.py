"""Pipeline orquestador del chat: intent → agent → formatter.

Diseñado para ser llamado desde el WS handler. Soporta callbacks para
notificar al cliente en tiempo real cada etapa (ack inicial, tool calls,
respuesta final).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import Conversation, Message, MessageRole
from bovapp.services.agent import ToolCallRecord, run_agent
from bovapp.services.auth import DEFAULT_USER_ID
from bovapp.services.formatter import humanize_response
from bovapp.services.intent import IntentResult, classify_intent
from bovapp.services.pdf_uploads import get_metadata as _get_upload_meta
from bovapp.services.timezone import today_lima


@dataclass(slots=True)
class ChatResult:
    conversation_id: int
    user_message_id: int
    assistant_message_id: int
    acknowledgment: str
    final_text: str
    tool_calls: list[ToolCallRecord]


# Callbacks que el WS puede pasar para reportar progreso en vivo
OnAck = Callable[[str], Awaitable[None]] | None
OnToolCall = Callable[[str, dict[str, Any], dict[str, Any]], Awaitable[None]] | None


async def run_chat_turn(
    *,
    db: AsyncSession,
    conversation_id: int | None,
    user_message: str,
    attachments: list[dict[str, str]] | None = None,
    on_ack: OnAck = None,
    on_tool_call: OnToolCall = None,
    today: date | None = None,
    current_user_id: UUID | None = None,
    slides_mode: bool = False,
    quick_mode: bool = False,
) -> ChatResult:
    """Ejecuta un turno completo del chat. Persiste todo en BD.

    `attachments` es una lista opcional de `{file_id, kind}`. Por cada archivo
    válido se construye un prefijo `[adjunto_pdf:FID] "nombre.pdf" (N páginas)`
    que se prepende al mensaje que ven los LLMs (intent y agent). El usuario
    ve el mensaje original limpio en la UI — solo los LLMs ven el prefijo,
    que les permite invocar `analyze_uploaded_pdf(file_id=FID)` cuando haga
    falta.
    """
    today = today or today_lima()
    # Si el caller no pasó user_id, caemos al user default. Esto mantiene
    # compat con código viejo durante la transición a auth completa.
    user_id: UUID = current_user_id or DEFAULT_USER_ID

    # display_name del usuario para que Sia se dirija por nombre (no "tu papá").
    from bovapp.models import User as _User  # local import para evitar ciclos
    user_row = await db.get(_User, user_id)
    user_name = (
        (user_row.display_name or "").strip() if user_row else ""
    ) or "el usuario"

    # Construir prefijo de adjuntos (solo para los LLMs, NO se persiste en BD).
    attachment_prefix = _build_attachment_prefix(attachments or [])
    enriched_user_message = (
        f"{attachment_prefix}\n\n{user_message}" if attachment_prefix else user_message
    )

    # 1) Cargar o crear conversación + persistir mensaje del usuario
    if conversation_id is None:
        conv = Conversation(user_id=user_id, title=_title_from(user_message))
        db.add(conv)
        await db.flush()
    else:
        conv = await db.get(Conversation, conversation_id)
        if conv is None or conv.user_id != user_id:
            # En quick_mode (asistente rápido por voz), si la conv que el
            # cliente tiene cacheada YA no existe (user la borró del historial
            # web, por ejemplo), creamos una nueva en silencio. Sin error.
            # Para el chat web normal SÍ erroreamos — es un bug del cliente
            # que envíe un conv_id inválido.
            if quick_mode:
                conv = Conversation(
                    user_id=user_id, title=_title_from(user_message),
                )
                db.add(conv)
                await db.flush()
            else:
                raise ValueError(f"Conversación {conversation_id} no existe")

    user_msg = Message(
        conversation_id=conv.id,
        role=MessageRole.USER,
        content=user_message,
    )
    db.add(user_msg)
    await db.flush()
    conv.last_message_at = datetime.now(timezone.utc)

    # Cargar historial previo (sin contar el mensaje que acabamos de meter)
    history = list(
        (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .where(Message.id != user_msg.id)
                .order_by(Message.id)
            )
        )
        .scalars()
        .all()
    )

    # 2) Intent + acknowledgment
    #    Le pasamos el mensaje ENRIQUECIDO (con prefijo de adjuntos si hay)
    #    para que el intent classifier sepa que hay PDFs disponibles.
    #
    #    **quick_mode (asistente rápido por voz)**: saltamos el intent classifier
    #    para ahorrar 1 LLM call (~500-800ms). Para el asistente rápido por voz
    #    no necesitamos clasificar chitchat porque:
    #      - El user habló (intencionalmente, no por accidente)
    #      - Si dijo un saludo puro, el agent contesta breve y listo
    #      - El "ack" intermedio ya no es útil porque la UI muestra
    #        "Sia está procesando…" mientras esperamos.
    if quick_mode:
        intent = IntentResult(
            kind="execute",
            acknowledgment="",
            instruction=enriched_user_message,
            final_response="",
            tokens_prompt=0,
            tokens_completion=0,
        )
    else:
        intent = await classify_intent(
            enriched_user_message, history, today, user_name=user_name
        )
        # Override de seguridad: si el usuario sólo dijo "hola", "gracias", etc. y
        # el planner igual lo clasificó como execute (a veces pasa con reasoning),
        # forzamos chitchat para evitar el "Vale, lo reviso..." absurdo.
        if intent.kind == "execute" and _is_pure_greeting_or_thanks(user_message):
            intent = IntentResult(
                kind="chitchat",
                acknowledgment="",
                instruction="",
                final_response=_default_greeting_response(user_message, user_name),
                tokens_prompt=intent.tokens_prompt,
                tokens_completion=intent.tokens_completion,
            )
        if on_ack is not None and intent.acknowledgment:
            try:
                await on_ack(intent.acknowledgment)
            except Exception:
                pass

    # 3) Si es chitchat (saludo/charla casual), saltamos agente y formatter
    if intent.kind == "chitchat":
        final_text = intent.final_response or "Hola."
        tool_call_records: list[ToolCallRecord] = []
        agent_tokens_p = 0
        agent_tokens_c = 0
        formatter_tokens_p = 0
        formatter_tokens_c = 0
        model_label = "openai-intent"
    else:
        # Flujo completo: agente + formatter.
        # Defensa: si el intent classifier no incluyó la mención de los adjuntos
        # en su instruction, los agregamos al final como nota — así el agent
        # tiene los file_ids disponibles para llamar `analyze_uploaded_pdf`.
        instruction = intent.instruction
        if (
            attachment_prefix
            and "[adjunto_pdf:" not in instruction
            and "[factura:" not in instruction
        ):
            instruction = (
                f"{instruction}\n\nContexto adicional (adjuntos del usuario en este "
                f"mensaje):\n{attachment_prefix}"
            )
        # Nota: `slides_mode` quedó como compat (Fase 8.1). El flujo unificado
        # de slides es ahora el ÚNICO — el agent siempre llama generate_slide_preview
        # para reportes, no hay otro flujo.
        _ = slides_mode  # parámetro de compat, sin efecto

        agent_result = await run_agent(
            instruction=instruction,
            history=history,
            db=db,
            today=today,
            on_tool_call=on_tool_call,
            current_user_id=user_id,
            slides_mode=slides_mode,
            user_name=user_name,
            quick_mode=quick_mode,
        )

        # **quick_mode**: saltamos el formatter ("humanizer") para ahorrar
        # ~500-800ms más. Pero aplicamos `humanize_for_voice` a la respuesta
        # — un transformador determinista que quita listas con guiones,
        # convierte fechas a forma hablada ("04/01" → "el 4 de enero") y
        # aplana saltos de línea. Esto es CRÍTICO para el modo voz porque
        # esos formatos hacen que el TTS suene a robot y se vea fea la card.
        if quick_mode:
            from bovapp.services.tts import humanize_for_voice
            raw_text = agent_result.final_text or "Listo."
            final_text = humanize_for_voice(raw_text)
            tool_call_records = agent_result.tool_calls
            agent_tokens_p = agent_result.tokens_prompt
            agent_tokens_c = agent_result.tokens_completion
            formatter_tokens_p = 0
            formatter_tokens_c = 0
            model_label = f"{getattr(agent_result, 'model_used', '') or 'voz'}-quick"
        else:
            tools_summary = _summarize_tool_calls(agent_result.tool_calls)
            formatted = await humanize_response(
                user_message=user_message,
                agent_text=agent_result.final_text,
                tool_calls_summary=tools_summary,
                user_name=user_name,
            )

            final_text = formatted.text or agent_result.final_text or "Listo."
            tool_call_records = agent_result.tool_calls
            agent_tokens_p = agent_result.tokens_prompt
            agent_tokens_c = agent_result.tokens_completion
            formatter_tokens_p = formatted.tokens_prompt
            formatter_tokens_c = formatted.tokens_completion
            model_label = "deepseek+openai"

    # 4) Persistir mensaje del assistant (con metadata de tool calls)
    assistant_msg = Message(
        conversation_id=conv.id,
        role=MessageRole.ASSISTANT,
        content=final_text,
        tool_calls=(
            [
                {"name": tc.name, "args": tc.args, "result": tc.result}
                for tc in tool_call_records
            ]
            if tool_call_records
            else None
        ),
        model=model_label,
        tokens_prompt=intent.tokens_prompt + agent_tokens_p + formatter_tokens_p,
        tokens_completion=intent.tokens_completion + agent_tokens_c + formatter_tokens_c,
    )
    db.add(assistant_msg)
    conv.last_message_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assistant_msg)

    return ChatResult(
        conversation_id=conv.id,
        user_message_id=user_msg.id,
        assistant_message_id=assistant_msg.id,
        acknowledgment=intent.acknowledgment,
        final_text=final_text,
        tool_calls=tool_call_records,
    )


# ─────────────────────────── helpers ───────────────────────────


def _build_attachment_prefix(attachments: list[dict[str, str]]) -> str:
    """Devuelve un prefijo legible por el LLM listando los archivos adjuntos.

    Solo se incluyen attachments cuyo file_id resuelve a un upload válido y no
    expirado. Si ninguno es válido, devuelve string vacío.

    El marcador es `[adjunto_pdf:abc...]` por compat histórica con el agent
    prompt (el LLM lo reconoce). Aunque el archivo NO sea un PDF, mantenemos
    ese token — la tool `analyze_uploaded_pdf` sabe leer todos los tipos
    soportados (PDF/DOCX/PPTX/XLSX/XML) y devuelve `file_type` en el result.

    Formato:
        [Adjuntos del usuario en este mensaje:
        - [adjunto_pdf:abc...] "factura.pdf" (3 páginas, 234 KB) — tipo: pdf
        - [adjunto_pdf:xyz...] "contrato.docx" (1 sección, 28 KB) — tipo: docx
        - [adjunto_pdf:def...] "(archivo no encontrado o expirado)"]
    """
    if not attachments:
        return ""
    lines: list[str] = []
    for att in attachments:
        # Facturas/comprobantes: vienen como `invoice_id` (persistente, ya con OCR
        # corrido al subirse a /api/invoices). Marcador `[factura:N]` que el LLM
        # reconoce para llamar `process_invoice`. No validamos ownership acá —
        # process_invoice lo hace y devuelve error si no es del user.
        inv_id = att.get("invoice_id")
        if inv_id:
            lines.append(
                f"- [factura:{inv_id}] (factura/comprobante que el usuario acaba "
                "de adjuntar — procésala con process_invoice, NO con analyze_uploaded_pdf)"
            )
            continue
        fid = att.get("file_id")
        if not fid:
            continue
        # `kind` ya no filtra — aceptamos cualquier tipo. El campo se mantiene
        # en el WS payload por compat pero su valor no se valida acá.
        meta = _get_upload_meta(fid)
        if meta is None:
            lines.append(
                f"- [adjunto_pdf:{fid}] (archivo no encontrado o expirado; "
                "pídele al usuario que lo vuelva a subir si lo necesita)"
            )
            continue
        size_kb = max(1, meta.size_bytes // 1024)
        # Etiqueta de páginas según tipo (página/slide/hoja/sección)
        unit = {
            "pdf": "página" if meta.pages == 1 else "páginas",
            "pptx": "slide" if meta.pages == 1 else "slides",
            "xlsx": "hoja" if meta.pages == 1 else "hojas",
            "docx": "documento",
            "xml": "estructura",
        }.get(meta.file_type, "página" if meta.pages == 1 else "páginas")
        page_str = f"{meta.pages} {unit}" if meta.file_type in ("pdf", "pptx", "xlsx") else unit
        lines.append(
            f'- [adjunto_pdf:{fid}] "{meta.original_name}" '
            f"({page_str}, {size_kb} KB) — tipo: {meta.file_type}"
        )
    if not lines:
        return ""
    return "[Adjuntos del usuario en este mensaje:\n" + "\n".join(lines) + "]"


def _title_from(text: str, max_len: int = 50) -> str:
    t = " ".join(text.split())
    return t if len(t) <= max_len else t[: max_len - 1] + "…"


def _summarize_tool_calls(tcs: list[ToolCallRecord]) -> str:
    if not tcs:
        return ""
    lines = []
    for tc in tcs:
        if "error" in tc.result:
            lines.append(f"- {tc.name}: ERROR ({tc.result['error']})")
        else:
            ok = tc.result.get("ok")
            lines.append(f"- {tc.name}: {'OK' if ok else 'consulta hecha'}")
    return "\n".join(lines)


# Saludos y agradecimientos puros que NUNCA deberían ir al agente. Con reasoning
# el planner a veces los clasifica como execute igual; los interceptamos.
_PURE_GREETINGS = {
    "hola", "ola", "holi", "hi", "hey", "hello", "buenas", "buenos dias",
    "buenos días", "buen día", "buen dia", "buenas tardes", "buenas noches",
    "saludos", "qué tal", "que tal", "como estas", "cómo estás", "cómo estas",
    "como estás",
}
_PURE_THANKS = {
    "gracias", "thanks", "ok", "okey", "okay", "dale", "perfecto", "listo",
    "genial", "buenisimo", "buenísimo", "de una", "bacán",
}


def _is_pure_greeting_or_thanks(msg: str) -> bool:
    """True si el mensaje del usuario es SOLO un saludo o un agradecimiento
    corto, sin operación. Tolera signos de puntuación, emojis y mayúsculas."""
    import re
    cleaned = re.sub(r"[!?.,¡¿\s😊✨🚌💸👍🙏]+", " ", msg.strip().lower()).strip()
    if not cleaned or len(cleaned) > 30:
        return False
    return cleaned in _PURE_GREETINGS or cleaned in _PURE_THANKS


def _default_greeting_response(msg: str, user_name: str) -> str:
    """Respuesta de fallback cuando interceptamos un saludo/agradecimiento que
    el planner mal-clasificó como execute."""
    import re
    cleaned = re.sub(r"[!?.,¡¿\s]+", " ", msg.strip().lower()).strip()
    if cleaned in _PURE_THANKS:
        return f"¡De nada, {user_name}! Cualquier cosa avísame 😊"
    return f"¡Hola, {user_name}! ¿En qué te ayudo? 😊"

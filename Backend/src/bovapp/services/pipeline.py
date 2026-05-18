"""Pipeline orquestador del chat: intent → agent → formatter.

Diseñado para ser llamado desde el WS handler. Soporta callbacks para
notificar al cliente en tiempo real cada etapa (ack inicial, tool calls,
respuesta final).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import Conversation, Message, MessageRole
from bovapp.services.agent import ToolCallRecord, run_agent
from bovapp.services.formatter import humanize_response
from bovapp.services.intent import classify_intent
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
    on_ack: OnAck = None,
    on_tool_call: OnToolCall = None,
    today: date | None = None,
) -> ChatResult:
    """Ejecuta un turno completo del chat. Persiste todo en BD."""
    today = today or today_lima()

    # 1) Cargar o crear conversación + persistir mensaje del usuario
    if conversation_id is None:
        conv = Conversation(title=_title_from(user_message))
        db.add(conv)
        await db.flush()
    else:
        conv = await db.get(Conversation, conversation_id)
        if conv is None:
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
    intent = await classify_intent(user_message, history, today)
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
        # Flujo completo: agente + formatter
        agent_result = await run_agent(
            instruction=intent.instruction,
            history=history,
            db=db,
            today=today,
            on_tool_call=on_tool_call,
        )

        tools_summary = _summarize_tool_calls(agent_result.tool_calls)
        formatted = await humanize_response(
            user_message=user_message,
            agent_text=agent_result.final_text,
            tool_calls_summary=tools_summary,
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

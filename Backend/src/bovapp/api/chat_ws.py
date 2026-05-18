"""WebSocket endpoint para el chat con el asistente.

Protocolo de mensajes (todos JSON):

Cliente → Servidor:
  {"type": "user_message", "conversation_id": int | null, "content": str}

Servidor → Cliente:
  {"type": "ack", "conversation_id": int}
    └─ inmediato al recibir el mensaje del usuario (la conv ya existe en BD)
  {"type": "assistant_ack", "content": str}
    └─ acknowledgment del intent classifier ("Dale, lo reviso.")
  {"type": "tool_call", "name": str, "args": dict, "result": dict}
    └─ se emite UNO por cada tool que DeepSeek ejecuta (visible en UI como cards)
  {"type": "assistant_message", "message_id": int, "content": str}
    └─ respuesta final del asistente, ya humanizada
  {"type": "error", "message": str}
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from bovapp.db import SessionLocal
from bovapp.services.pipeline import run_chat_turn

router = APIRouter()


@router.websocket("/ws")
async def chat_ws(ws: WebSocket) -> None:
    await ws.accept()
    try:
        while True:
            data = await ws.receive_json()
            if not isinstance(data, dict) or data.get("type") != "user_message":
                await ws.send_json(
                    {"type": "error", "message": "Esperaba {'type': 'user_message', ...}"}
                )
                continue

            user_content = (data.get("content") or "").strip()
            if not user_content:
                await ws.send_json({"type": "error", "message": "content vacío"})
                continue

            conv_id = data.get("conversation_id")

            # Callbacks para reportar progreso al cliente en vivo
            async def on_ack(text: str) -> None:
                await ws.send_json({"type": "assistant_ack", "content": text})

            async def on_tool_call(
                name: str, args: dict[str, Any], result: dict[str, Any]
            ) -> None:
                await ws.send_json(
                    {"type": "tool_call", "name": name, "args": args, "result": result}
                )

            async with SessionLocal() as db:
                # ACK inicial: la conversación está/queda creada
                # (lo emitimos después del run_chat_turn para tener el conv_id real)
                try:
                    result = await run_chat_turn(
                        db=db,
                        conversation_id=conv_id,
                        user_message=user_content,
                        on_ack=on_ack,
                        on_tool_call=on_tool_call,
                    )
                except ValueError as exc:
                    await ws.send_json({"type": "error", "message": str(exc)})
                    continue
                except Exception as exc:  # noqa: BLE001
                    await ws.send_json(
                        {"type": "error", "message": f"Error en el pipeline: {exc}"}
                    )
                    continue

            # Si es conversación nueva, mando el conv_id por separado para que
            # el cliente pueda guardarlo y usarlo en mensajes siguientes
            if conv_id is None:
                await ws.send_json(
                    {"type": "ack", "conversation_id": result.conversation_id}
                )

            await ws.send_json(
                {
                    "type": "assistant_message",
                    "message_id": result.assistant_message_id,
                    "content": result.final_text,
                }
            )

    except WebSocketDisconnect:
        return
    except Exception as exc:  # noqa: BLE001
        try:
            await ws.send_json({"type": "error", "message": f"Server error: {exc}"})
        finally:
            await ws.close(code=status.WS_1011_INTERNAL_ERROR)


@router.get("/_ping")
async def _ping() -> dict[str, str]:
    return {"status": "chat ws router up"}

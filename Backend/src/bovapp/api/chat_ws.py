"""WebSocket endpoint para el chat con el asistente.

Protocolo de mensajes:

Cliente → Servidor (JSON):
  {
    "type": "user_message",
    "conversation_id": int | null,
    "content": str,
    "attachments": [                      # opcional
      {"file_id": str, "kind": "pdf"},    # archivo temporal (PDF/DOCX/XLSX/XML)
      {"invoice_id": int, "kind": "factura"}  # factura ya subida a /api/invoices
    ],
    "tts_enabled": bool                   # opcional, default true. Cuando false,
                                           # el server NO llama a ElevenLabs (no
                                           # gasta créditos). El usuario tiene la
                                           # voz silenciada en su UI.
  }

  Nota: `slides_mode` se ignora (compat) — desde la Fase 8.1 los reportes
  siempre usan preview inline. El campo se acepta para no romper clientes
  viejos pero no tiene efecto.

Servidor → Cliente:
  — JSON frames:
    {"type": "ack", "conversation_id": int}
    {"type": "assistant_ack", "content": str}
    {"type": "tool_call", "name": str, "args": dict, "result": dict}
    {"type": "assistant_message", "message_id": int, "content": str}
    {"type": "error", "message": str}
  — Binary frame (inmediatamente después de assistant_message):
    audio/mpeg bytes del TTS de Sia (ElevenLabs)
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from bovapp.db import SessionLocal
from bovapp.services.auth import get_user_from_ws
from bovapp.services.pipeline import run_chat_turn
from bovapp.services.tts import TtsError, numbers_to_spoken, synthesize

router = APIRouter()


@router.websocket("/ws")
async def chat_ws(ws: WebSocket) -> None:
    # Autenticación: leemos la cookie `bov_access` del handshake. Si no hay
    # sesión válida, cerramos con 1008 (Policy Violation) antes de aceptar.
    async with SessionLocal() as auth_db:
        ws_user = await get_user_from_ws(ws, auth_db)
    if ws_user is None:
        await ws.close(code=1008, reason="No autorizado: inicia sesión")
        return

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
            slides_mode = bool(data.get("slides_mode") or False)
            # TTS opt-in: por default el cliente puede mandar tts_enabled=true
            # cuando el usuario tiene la voz activada. Si NO viene el campo (cliente
            # viejo) → asumimos false para NO gastar créditos por accidente.
            tts_enabled = bool(data.get("tts_enabled") or False)
            # quick_mode (asistente rápido por voz): saltamos intent classifier
            # + formatter para responder más rápido. Reduce ~1-1.5s de latencia.
            # Default false para no romper el chat web normal.
            quick_mode = bool(data.get("quick_mode") or False)

            # Parsear y validar attachments: solo aceptamos items con file_id string.
            # Cualquier item malformado se descarta silenciosamente para no romper
            # el chat (el LLM no verá el adjunto, pero podrá responder igual).
            raw_attachments = data.get("attachments") or []
            attachments: list[dict[str, str]] = []
            if isinstance(raw_attachments, list):
                for item in raw_attachments:
                    if not isinstance(item, dict):
                        continue
                    # Facturas: el frontend las sube a /api/invoices (persistente,
                    # con OCR) y manda `invoice_id` acá. Se procesan con process_invoice.
                    inv_id = item.get("invoice_id")
                    if inv_id is not None:
                        try:
                            inv_id_int = int(inv_id)
                        except (TypeError, ValueError):
                            continue
                        attachments.append({
                            "invoice_id": str(inv_id_int),
                            "kind": "factura",
                        })
                        continue
                    # Archivos temporales (PDF/DOCX/PPTX/XLSX/XML): `file_id`.
                    fid = item.get("file_id")
                    if not isinstance(fid, str) or not fid:
                        continue
                    attachments.append({
                        "file_id": fid,
                        "kind": str(item.get("kind") or "pdf"),
                    })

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
                try:
                    result = await run_chat_turn(
                        db=db,
                        conversation_id=conv_id,
                        user_message=user_content,
                        attachments=attachments,
                        on_ack=on_ack,
                        on_tool_call=on_tool_call,
                        current_user_id=ws_user.id,
                        slides_mode=slides_mode,
                        quick_mode=quick_mode,
                    )
                except ValueError as exc:
                    await ws.send_json({"type": "error", "message": str(exc)})
                    continue
                except Exception as exc:  # noqa: BLE001
                    await ws.send_json(
                        {"type": "error", "message": f"Error en el pipeline: {exc}"}
                    )
                    continue

            # Enviamos `ack` con el conv_id efectivo en estos casos:
            #  - conv_id original era None (conversación nueva), o
            #  - el backend reemplazó un conv_id inválido por uno nuevo
            #    (ej. en quick_mode cuando el user borró la conv del historial)
            # Sin esto, el cliente seguiría usando el conv_id viejo cacheado.
            if conv_id is None or conv_id != result.conversation_id:
                await ws.send_json(
                    {"type": "ack", "conversation_id": result.conversation_id}
                )

            # 1) Enviar mensaje de texto del assistant.
            #    Los tool_calls van EMBEBIDOS acá (además de los frames
            #    `tool_call` sueltos) para que el cliente arme la card desde el
            #    MISMO frame que el texto — imposible perderla por una carrera
            #    de orden entre frames. El cliente filtra las mutating.
            await ws.send_json(
                {
                    "type": "assistant_message",
                    "message_id": result.assistant_message_id,
                    "content": result.final_text,
                    "tool_calls": [
                        {"name": tc.name, "args": tc.args, "result": tc.result}
                        for tc in result.tool_calls
                    ],
                }
            )

            # 2) Enviar audio TTS como frame binario (MP3).
            #
            # Reglas de generación:
            #   a) tts_enabled=false (cliente no quiere voz) → no generar.
            #   b) final_text vacío → no hay nada para leer.
            #   c) Resto → generar.
            #
            # NOTA: antes filtrábamos TTS para acciones con tool mutating
            # (gasto/ingreso/día) porque la card visual alcanzaba. Pero el
            # user quiere que Sia siempre le LEA lo que entendió en voz alta,
            # también para acciones. La nota debajo de la card y el "Toca
            # Listo para guardar" van por el audio cuando la bocina está ON.
            should_tts = bool(tts_enabled) and bool(result.final_text)

            if should_tts:
                try:
                    # Convertir números a palabras para que ElevenLabs los lea
                    # naturalmente: "S/ 2,219.75" → "dos mil doscientos diecinueve
                    # punto siete cinco". El texto original (con números) se
                    # muestra en pantalla en el assistant_message de arriba.
                    tts_text = numbers_to_spoken(result.final_text)
                    # En quick_mode (asistente rápido por voz) hablamos al
                    # máximo permitido por ElevenLabs (1.2x). Es el techo
                    # antes de sonar "chipmunk" — la conversación tipo
                    # "secretaria al teléfono ágil" pide este ritmo. La web
                    # se mantiene en 1.0 (normal) porque el chat es más
                    # reflexivo.
                    tts_speed = 1.2 if quick_mode else 1.0
                    audio = await synthesize(tts_text, speed=tts_speed)
                    await ws.send_bytes(audio)
                    import logging
                    logging.getLogger(__name__).info(
                        f"TTS enviado: {len(audio)} bytes a speed={tts_speed} "
                        f"para texto: {tts_text[:60]!r}"
                    )
                except TtsError as tts_exc:
                    import logging
                    logging.getLogger(__name__).error(
                        f"TTS error (no envío audio): {tts_exc}"
                    )
                except Exception as exc:
                    import logging
                    logging.getLogger(__name__).exception(
                        f"TTS excepción inesperada: {exc}"
                    )

    except WebSocketDisconnect:
        return
    except Exception as exc:  # noqa: BLE001
        # Doble protección: el WS puede estar ya cerrado (cliente abandonó la
        # pantalla, red caída, etc). Si tratamos de mandar error o cerrar
        # encima de un WS muerto, starlette tira RuntimeError. Lo silenciamos
        # porque ya estamos en el cleanup final — no hay nada que reportar.
        try:
            await ws.send_json({"type": "error", "message": f"Server error: {exc}"})
        except Exception:
            pass  # WS ya cerrado por el cliente
        try:
            await ws.close(code=status.WS_1011_INTERNAL_ERROR)
        except Exception:
            pass  # WS ya cerrado


@router.get("/_ping")
async def _ping() -> dict[str, str]:
    return {"status": "chat ws router up"}

"""WebSocket proxy entre el browser y ElevenLabs Scribe Realtime.

¿Por qué un proxy en vez de hablar directo desde el browser?
- No queremos exponer la API key de ElevenLabs en el frontend.
- Centralizamos retries/errores y podemos transformar los mensajes si el día de
  mañana cambia el upstream.

Protocolo cliente ↔ servidor (este WS):

Browser → Server (frames del WS):
  - **Binary frame**: chunk de audio PCM 16-bit little-endian mono a 16 kHz.
    El AudioWorklet del frontend genera estos chunks (~50 ms cada uno).
  - **Text frame JSON**:
      {"type": "config", "language_code": "es"}        # opcional, antes del primer audio
      {"type": "commit"}                               # forzar commit manual (no usado con VAD)
      {"type": "stop"}                                 # cerrar la sesión limpiamente

Server → Browser (text frames JSON):
  {"type": "ready"}                                    # conexión upstream OK
  {"type": "partial", "text": "..."}                   # transcripción parcial (interim)
  {"type": "final",   "text": "..."}                   # transcripción comprometida (final)
  {"type": "error",   "message": "..."}                # algo falló (auth, quota, red)
  {"type": "closed"}                                   # upstream cerró la sesión
"""
from __future__ import annotations

import asyncio
import json
import logging

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import BaseModel
from websockets.asyncio.client import ClientConnection
from websockets.exceptions import ConnectionClosed

from bovapp.db import SessionLocal
from bovapp.models import User
from bovapp.services.auth import get_current_user, get_user_from_ws
from bovapp.services.stt import (
    DEFAULT_SAMPLE_RATE,
    ERROR_MESSAGE_TYPES,
    SttConfig,
    SttError,
    encode_audio_chunk,
    encode_commit,
    open_stt_session,
    transcribe_audio_blocking,
)

logger = logging.getLogger(__name__)

router = APIRouter()


async def _pump_browser_to_upstream(
    browser: WebSocket,
    upstream: ClientConnection,
    sample_rate: int,
) -> None:
    """Lee del browser y forwardea al WS de ElevenLabs.

    - Audio binario → JSON `input_audio_chunk` base64.
    - JSON {"type":"commit"} → mensaje commit.
    - JSON {"type":"stop"} → cerrar upstream limpiamente.
    """
    try:
        while True:
            msg = await browser.receive()
            # Diferenciamos por tipo del frame ASGI WS
            if msg["type"] == "websocket.disconnect":
                return
            if (data := msg.get("bytes")) is not None:
                payload = encode_audio_chunk(data, sample_rate=sample_rate)
                await upstream.send(json.dumps(payload))
                continue
            if (text := msg.get("text")) is not None:
                try:
                    obj = json.loads(text)
                except json.JSONDecodeError:
                    continue
                mtype = obj.get("type")
                if mtype == "commit":
                    await upstream.send(json.dumps(encode_commit()))
                elif mtype == "stop":
                    # Graceful stop: mandamos un commit final para que ElevenLabs flushee
                    # cualquier audio pendiente (el último fragmento puede no haber
                    # disparado el VAD todavía si el usuario hace stop sin pausa).
                    # NO cerramos el upstream acá: dejamos que la tarea de download
                    # reciba el committed_transcript final y que el upstream cierre
                    # cuando el cliente cierre o cuando el server lo haga.
                    try:
                        await upstream.send(json.dumps(encode_commit()))
                    except ConnectionClosed:
                        pass
                    return
                # 'config' u otros tipos los ignoramos por ahora (config va en query params)
    except WebSocketDisconnect:
        # El browser cerró; cerrar upstream también
        try:
            await upstream.close(code=1000, reason="client disconnect")
        except ConnectionClosed:
            pass


async def _pump_upstream_to_browser(
    browser: WebSocket,
    upstream: ClientConnection,
) -> None:
    """Lee de ElevenLabs y forwardea al browser como JSON normalizado."""
    try:
        async for raw in upstream:
            try:
                obj = json.loads(raw) if isinstance(raw, str) else json.loads(raw.decode())
            except json.JSONDecodeError:
                continue

            mtype = obj.get("message_type") or obj.get("type")
            if mtype == "session_started":
                await browser.send_json({"type": "ready"})
            elif mtype == "partial_transcript":
                text = obj.get("text") or ""
                await browser.send_json({"type": "partial", "text": text})
            elif mtype in ("committed_transcript", "committed_transcript_with_timestamps"):
                text = obj.get("text") or ""
                await browser.send_json({"type": "final", "text": text})
            elif mtype in ERROR_MESSAGE_TYPES:
                msg = obj.get("message") or obj.get("error") or mtype
                await browser.send_json(
                    {"type": "error", "message": f"{mtype}: {msg}"}
                )
            # Otros tipos los ignoramos (debug logs, keepalives)
    except ConnectionClosed:
        # Upstream cerró; avisamos al browser
        try:
            await browser.send_json({"type": "closed"})
        except (WebSocketDisconnect, RuntimeError):
            pass


@router.websocket("/ws")
async def stt_ws(ws: WebSocket) -> None:
    """Endpoint del proxy STT. El browser se conecta acá y nosotros hablamos con ElevenLabs."""
    # Auth por cookie en el handshake (mismo patrón que chat_ws)
    async with SessionLocal() as auth_db:
        ws_user = await get_user_from_ws(ws, auth_db)
    if ws_user is None:
        await ws.close(code=1008, reason="No autorizado: inicia sesión")
        return

    await ws.accept()

    # Permitimos override del language vía query (?lang=es) si en el futuro lo necesitamos
    lang = ws.query_params.get("lang", "es")
    sample_rate = int(ws.query_params.get("sample_rate", DEFAULT_SAMPLE_RATE))
    cfg = SttConfig(language_code=lang)

    try:
        async with open_stt_session(cfg) as upstream:
            # Aviso preliminar de que estamos listos (antes de que llegue session_started del upstream)
            await ws.send_json({"type": "ready"})

            # Dos tareas concurrentes: browser→upstream y upstream→browser
            t_up = asyncio.create_task(
                _pump_browser_to_upstream(ws, upstream, sample_rate)
            )
            t_down = asyncio.create_task(_pump_upstream_to_browser(ws, upstream))
            done, pending = await asyncio.wait(
                {t_up, t_down}, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            # Drenar excepciones para que no queden warnings
            for task in done | pending:
                try:
                    await task
                except (asyncio.CancelledError, Exception):  # noqa: BLE001
                    pass
    except SttError as exc:
        try:
            await ws.send_json({"type": "error", "message": str(exc)})
        finally:
            try:
                await ws.close(code=status.WS_1011_INTERNAL_ERROR)
            except RuntimeError:
                pass
        return
    except WebSocketDisconnect:
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("STT WS error")
        try:
            await ws.send_json({"type": "error", "message": f"Server error: {exc}"})
        finally:
            try:
                await ws.close(code=status.WS_1011_INTERNAL_ERROR)
            except RuntimeError:
                pass


@router.get("/_ping")
async def _ping() -> dict[str, str]:
    return {"status": "stt ws router up"}


# ─────────────────────────── BATCH (REST) ───────────────────────────
#
# Endpoint para la app Android (asistente rápido): el cliente acumula todo
# el audio mientras graba y al soltar el mic nos manda el archivo completo
# para que Scribe v1 lo transcriba con contexto total. Mucho más preciso
# que el realtime para frases cortas.


class TranscribeResponse(BaseModel):
    text: str
    language_code: str = "es"


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_batch(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(..., description="Audio (WAV recomendado, 16 kHz mono)"),
    language_code: str = Query("es", min_length=2, max_length=5),
) -> TranscribeResponse:
    """Transcripción batch para clientes nativos (Android/iOS).

    El cliente graba audio completo localmente y lo manda como multipart.
    Devolvemos el texto ya consolidado por Scribe v1.
    """
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Archivo de audio vacío"
        )
    # Cota dura para evitar abuso/OOM (5 MB ≈ 2.6 min de WAV 16k mono).
    MAX_AUDIO_BYTES = 5 * 1024 * 1024
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Audio demasiado grande (máx {MAX_AUDIO_BYTES // (1024 * 1024)} MB)",
        )

    content_type = file.content_type or "audio/wav"
    try:
        text = await transcribe_audio_blocking(
            audio_bytes=audio_bytes,
            content_type=content_type,
            language_code=language_code,
        )
    except SttError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    return TranscribeResponse(text=text, language_code=language_code)

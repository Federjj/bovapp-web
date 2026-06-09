"""Cliente ElevenLabs Speech-to-Text Realtime (Scribe v2).

Abre un WebSocket contra `wss://api.elevenlabs.io/v1/speech-to-text/realtime`
y expone helpers para mandar chunks de audio PCM y parsear respuestas.

El frontend del browser captura el mic, resamplea a 16 kHz PCM int16 mono, y nos
envía chunks binarios por nuestro `/api/stt/ws`. Acá los reempaquetamos en el
formato JSON que pide ElevenLabs (`input_audio_chunk` con `audio_base_64`).

Docs: https://elevenlabs.io/docs/api-reference/speech-to-text/v-1-speech-to-text-realtime

También expone `transcribe_audio_blocking()` para el modo BATCH (Scribe v2):
el cliente manda el audio completo y recibe una transcripción más precisa
porque el modelo ve todo el contexto antes de decidir las palabras.
Usado por la app móvil (asistente rápido) como fallback de mejor precisión.
"""
from __future__ import annotations

import base64
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator
from urllib.parse import urlencode

import httpx
import websockets
from websockets.asyncio.client import ClientConnection

from bovapp.config import get_settings

logger = logging.getLogger(__name__)


class SttError(Exception):
    """Falla del provider STT."""


_ELEVENLABS_STT_WS = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"

# Sample rate del audio que enviamos. ElevenLabs Scribe v2 espera 16 kHz por defecto
# para `audio_format=pcm_16000`. El frontend hace el resampleo en el AudioWorklet.
DEFAULT_SAMPLE_RATE = 16000
DEFAULT_MODEL = "scribe_v2_realtime"
DEFAULT_LANGUAGE = "es"


@dataclass(slots=True)
class SttConfig:
    """Parámetros de la sesión de transcripción."""

    model_id: str = DEFAULT_MODEL
    language_code: str = DEFAULT_LANGUAGE
    audio_format: str = "pcm_16000"  # 16-bit PCM little-endian, 16 kHz, mono
    # `vad` = ElevenLabs detecta silencios y commitea automáticamente. Como el usuario
    # de BovApp habla en frases (no en monólogos largos), VAD nos da los `committed_transcript`
    # apenas termina una oración sin que tengamos que mandar `commit=true` manualmente.
    commit_strategy: str = "vad"
    # 1.2 s = compromise entre responsivo (no esperar demasiado para commitear) y
    # tolerante a pausas naturales del hablante (1.0 s cortaba a veces).
    vad_silence_threshold_secs: float = 1.2
    # Detección de idioma extra (por si tu papá mezcla con palabras en quechua/inglés).
    include_language_detection: bool = False
    include_timestamps: bool = False


def _build_ws_url(cfg: SttConfig) -> str:
    """Arma la URL del WS con los query params de configuración."""
    params: dict[str, str] = {
        "model_id": cfg.model_id,
        "language_code": cfg.language_code,
        "audio_format": cfg.audio_format,
        "commit_strategy": cfg.commit_strategy,
        "vad_silence_threshold_secs": str(cfg.vad_silence_threshold_secs),
        "include_language_detection": str(cfg.include_language_detection).lower(),
        "include_timestamps": str(cfg.include_timestamps).lower(),
    }
    return f"{_ELEVENLABS_STT_WS}?{urlencode(params)}"


@asynccontextmanager
async def open_stt_session(
    cfg: SttConfig | None = None,
) -> AsyncIterator[ClientConnection]:
    """Abre el WS de ElevenLabs Scribe Realtime con API key del settings.

    Uso:
        async with open_stt_session() as ws:
            await ws.send(json.dumps(encode_audio_chunk(pcm_bytes)))
            async for raw in ws:
                msg = json.loads(raw)
                ...
    """
    settings = get_settings()
    api_key = settings.elevenlabs_api_key
    if not api_key:
        raise SttError(
            "Falta ELEVENLABS_API_KEY. Configurala en Backend/.env y reinicia el container."
        )

    cfg = cfg or SttConfig()
    url = _build_ws_url(cfg)
    headers = [("xi-api-key", api_key)]

    try:
        # `max_size=None` evita el límite por default (1 MB) en mensajes entrantes —
        # los partial/committed transcripts son chicos pero por seguridad lo soltamos.
        async with websockets.connect(
            url, additional_headers=headers, max_size=None
        ) as ws:
            yield ws
    except websockets.InvalidStatus as exc:
        # 401 → API key inválida; 403 → quota; 429 → rate limit.
        code = exc.response.status_code
        raise SttError(f"ElevenLabs STT WS rechazó la conexión: HTTP {code}") from exc
    except websockets.WebSocketException as exc:
        raise SttError(f"Error WS hacia ElevenLabs STT: {exc}") from exc


def encode_audio_chunk(
    pcm_bytes: bytes,
    *,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    commit: bool = False,
) -> dict[str, object]:
    """Construye el mensaje JSON `input_audio_chunk` para ElevenLabs.

    `pcm_bytes` debe ser PCM 16-bit little-endian mono a `sample_rate`.
    Lo codificamos a base64 porque ese es el formato que pide el JSON de ElevenLabs.
    """
    return {
        "message_type": "input_audio_chunk",
        "audio_base_64": base64.b64encode(pcm_bytes).decode("ascii"),
        "sample_rate": sample_rate,
        "commit": commit,
    }


def encode_commit() -> dict[str, object]:
    """Mensaje para forzar el commit (cuando NO usamos VAD).

    Según la doc, el commit se manda como un `input_audio_chunk` vacío con
    `commit=true`. ElevenLabs flushea lo que tenga pendiente y emite el
    `committed_transcript` correspondiente.
    """
    return {
        "message_type": "input_audio_chunk",
        "audio_base_64": "",
        "sample_rate": DEFAULT_SAMPLE_RATE,
        "commit": True,
    }


# ────────────────────────── BATCH (Scribe v1) ──────────────────────────
#
# Modo no-streaming: el cliente nos manda el audio completo, nosotros lo
# pasamos a ElevenLabs Scribe v1 (REST) que devuelve la transcripción ya
# corregida con todo el contexto del audio. Más preciso que realtime para
# frases cortas porque el modelo ve todo antes de decidir.
#
# Endpoint: POST https://api.elevenlabs.io/v1/speech-to-text
# Docs:     https://elevenlabs.io/docs/api-reference/speech-to-text/convert

_ELEVENLABS_STT_REST = "https://api.elevenlabs.io/v1/speech-to-text"
DEFAULT_BATCH_MODEL = "scribe_v2"


async def transcribe_audio_blocking(
    *,
    audio_bytes: bytes,
    content_type: str = "audio/wav",
    language_code: str = DEFAULT_LANGUAGE,
    model_id: str = DEFAULT_BATCH_MODEL,
    timeout_secs: float = 30.0,
) -> str:
    """Transcribe `audio_bytes` con Scribe v1 (modo batch).

    Devuelve solo el `text`. Si ElevenLabs falla, lanza `SttError` con
    mensaje legible. Pensado para ser llamado desde el endpoint REST que
    consume la app Android (asistente rápido).

    Args:
        audio_bytes: contenido del archivo. Recomendado: WAV PCM 16 kHz mono.
        content_type: MIME type del archivo (audio/wav, audio/mpeg, etc.).
        language_code: ISO 639-1 — "es" para nosotros.
        model_id: "scribe_v1" por default (es el modelo batch oficial).
        timeout_secs: HTTP timeout. 30s aguanta audios largos (~2 min).
    """
    settings = get_settings()
    api_key = settings.elevenlabs_api_key
    if not api_key:
        raise SttError(
            "Falta ELEVENLABS_API_KEY. Configurala en Backend/.env y reinicia el container."
        )
    if not audio_bytes:
        raise SttError("Audio vacío")

    headers = {"xi-api-key": api_key}
    # ElevenLabs acepta multipart con `file` + form fields para los params.
    files = {
        "file": ("audio.wav", audio_bytes, content_type),
    }
    data = {
        "model_id": model_id,
        "language_code": language_code,
        # Desactivamos features que no necesitamos para acelerar y simplificar.
        "tag_audio_events": "false",
        "diarize": "false",
    }

    try:
        async with httpx.AsyncClient(timeout=timeout_secs) as client:
            resp = await client.post(
                _ELEVENLABS_STT_REST,
                headers=headers,
                files=files,
                data=data,
            )
    except httpx.TimeoutException as exc:
        raise SttError("Timeout llamando a ElevenLabs STT batch") from exc
    except httpx.HTTPError as exc:
        raise SttError(f"Error HTTP llamando a ElevenLabs STT batch: {exc}") from exc

    if resp.status_code >= 400:
        # 401 = key inválida; 403 = quota; 429 = rate limit; 422 = formato.
        try:
            err_body = resp.json()
            err_msg = err_body.get("detail", {}).get("message") or str(err_body)
        except Exception:  # noqa: BLE001
            err_msg = resp.text[:300]
        logger.warning(
            "Scribe batch falló: status=%d msg=%s", resp.status_code, err_msg
        )
        raise SttError(f"ElevenLabs STT batch HTTP {resp.status_code}: {err_msg}")

    try:
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise SttError(f"Respuesta de ElevenLabs no es JSON válido: {exc}") from exc

    text = (payload.get("text") or "").strip()
    return text


# Lista de tipos de error que ElevenLabs puede mandar. Los normalizamos como
# `{"type": "error", ...}` hacia el browser.
ERROR_MESSAGE_TYPES = frozenset({
    "auth_error",
    "quota_exceeded",
    "rate_limited",
    "transcriber_error",
    "input_error",
    "error",
    "commit_throttled",
    "unaccepted_terms",
    "queue_overflow",
    "resource_exhausted",
    "session_time_limit_exceeded",
    "chunk_size_exceeded",
    "insufficient_audio_activity",
})

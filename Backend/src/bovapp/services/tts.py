"""Cliente ElevenLabs Text-to-Speech.

Por ahora solo síntesis no-streaming (texto completo → audio MP3 completo).
Cuando agreguemos voz al WS, evolucionaremos a streaming chunked.

Docs: https://elevenlabs.io/docs/api-reference/text-to-speech
"""
from __future__ import annotations

import httpx

from bovapp.config import get_settings


class TtsError(Exception):
    """Falla del provider TTS."""


_ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"

# Settings de voz por defecto (estos balancean naturalidad vs latencia)
_DEFAULT_VOICE_SETTINGS = {
    "stability": 0.5,
    "similarity_boost": 0.75,
    "style": 0.0,
    "use_speaker_boost": True,
}


async def synthesize(
    text: str,
    *,
    voice_id: str | None = None,
    model: str | None = None,
    output_format: str = "mp3_44100_128",
) -> bytes:
    """Genera audio MP3 con ElevenLabs TTS.

    `output_format` opciones: mp3_44100_128 (default), mp3_22050_32, pcm_16000, etc.
    Devuelve los bytes crudos del audio para servir directamente al cliente.
    """
    settings = get_settings()
    api_key = settings.elevenlabs_api_key
    if not api_key:
        raise TtsError(
            "Falta ELEVENLABS_API_KEY. Configurala en Backend/.env y reinicia el container."
        )

    vid = voice_id or settings.elevenlabs_voice_id
    mid = model or settings.elevenlabs_model

    url = f"{_ELEVENLABS_BASE}/text-to-speech/{vid}"
    params = {"output_format": output_format}
    payload = {
        "text": text,
        "model_id": mid,
        "voice_settings": _DEFAULT_VOICE_SETTINGS,
    }
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    async with httpx.AsyncClient(timeout=60.0) as http:
        try:
            res = await http.post(url, params=params, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise TtsError(f"Error de red llamando a ElevenLabs: {exc}") from exc

    if res.status_code >= 400:
        # ElevenLabs devuelve JSON con detail cuando falla
        snippet = res.text[:500]
        raise TtsError(f"ElevenLabs HTTP {res.status_code}: {snippet}")
    if not res.content:
        raise TtsError("ElevenLabs devolvió cuerpo vacío")
    return res.content

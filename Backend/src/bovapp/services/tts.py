"""Cliente ElevenLabs Text-to-Speech.

Por ahora solo síntesis no-streaming (texto completo → audio MP3 completo).
Cuando agreguemos voz al WS, evolucionaremos a streaming chunked.

Docs: https://elevenlabs.io/docs/api-reference/text-to-speech
"""
from __future__ import annotations

import re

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

# ──────────────────────────────────────────────
#  Conversor de números → palabras (ES-pe)
# ──────────────────────────────────────────────

_UNIDADES = [
    "cero", "un", "dos", "tres", "cuatro", "cinco",
    "seis", "siete", "ocho", "nueve",
]
_DECENAS = [
    "", "diez", "veinte", "treinta", "cuarenta", "cincuenta",
    "sesenta", "setenta", "ochenta", "noventa",
]
_CENTENAS = [
    "", "cien", "doscientos", "trescientos", "cuatrocientos", "quinientos",
    "seiscientos", "setecientos", "ochocientos", "novecientos",
]
_ESPECIALES_10_19 = {
    11: "once", 12: "doce", 13: "trece", 14: "catorce", 15: "quince",
    16: "dieciséis", 17: "diecisiete", 18: "dieciocho", 19: "diecinueve",
}
_ESPECIALES_20_29 = {
    21: "veintiún", 22: "veintidós", 23: "veintitrés", 24: "veinticuatro",
    25: "veinticinco", 26: "veintiséis", 27: "veintisiete", 28: "veintiocho",
    29: "veintinueve",
}


def _int_to_words(n: int) -> str:
    """Convierte un entero positivo a palabras en español."""
    if n == 0:
        return "cero"
    if n == 100:
        return "cien"

    parts: list[str] = []

    # Millones
    millones = n // 1_000_000
    if millones > 0:
        if millones == 1:
            parts.append("un millón")
        else:
            parts.append(f"{_int_to_words(millones)} millones")
        n %= 1_000_000

    # Miles
    miles = n // 1_000
    if miles > 0:
        if miles == 1:
            parts.append("mil")
        else:
            parts.append(f"{_int_to_words(miles)} mil")
        n %= 1_000

    # Centenas
    centenas = n // 100
    if centenas > 0:
        if centenas == 1 and n % 100 == 0:
            parts.append("cien")
            n = 0
        else:
            parts.append(_CENTENAS[centenas])
        n %= 100

    # Decenas + unidades
    if n > 0:
        if n in _ESPECIALES_10_19:
            parts.append(_ESPECIALES_10_19[n])
        elif n in _ESPECIALES_20_29:
            parts.append(_ESPECIALES_20_29[n])
        else:
            d = n // 10
            u = n % 10
            if d >= 2:
                if u == 0:
                    parts.append(_DECENAS[d])
                else:
                    parts.append(f"{_DECENAS[d]} y {_UNIDADES[u]}")
            else:
                # d == 1 (10) — ya cubierto por especiales
                parts.append(_UNIDADES[u])

    return " ".join(parts)


# Regex que captura montos con "S/" obligatorio (con la barra), miles
# opcionales y decimales opcionales.
# Ej: "S/ 2,219.75", "S/400", "S/.50", "S/ 1,000"
_MONTO_RE = re.compile(
    r"S\s*/\.?\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def _replace_monto(m: re.Match) -> str:
    """Reemplaza un match de monto en soles con su versión HUMANA hablada.

    Ejemplos:
      - "S/ 5,274"     → "cinco mil doscientos setenta y cuatro soles"
      - "S/ 5,274.01"  → "cinco mil doscientos setenta y cuatro soles con un céntimo"
      - "S/ 5,274.50"  → "cinco mil doscientos setenta y cuatro soles con cincuenta céntimos"
      - "S/ 1"         → "un sol"
      - "S/ 1.00"      → "un sol"
      - "S/ 0.50"      → "cincuenta céntimos"
      - "S/ 0"         → "cero soles"
    """
    raw_num = m.group(1).replace(",", "")  # sacar separadores de miles
    if "." in raw_num:
        int_part, dec_part = raw_num.split(".", 1)
    else:
        int_part, dec_part = raw_num, ""

    entero = int(int_part) if int_part else 0
    # Centavos: padear a 2 dígitos para que "S/ 1.5" sea "1 con 50 centavos",
    # no "1 con 5 centavos".
    centavos = 0
    if dec_part:
        dec_clean = (dec_part + "00")[:2]
        try:
            centavos = int(dec_clean)
        except ValueError:
            centavos = 0

    parts: list[str] = []
    if entero > 0:
        soles_text = _int_to_words(entero)
        # "uno" → "un" (un sol, no uno sol)
        if entero == 1:
            soles_text = "un"
        elif soles_text.endswith(" uno"):
            soles_text = soles_text[:-4] + " un"
        elif soles_text.endswith("uno"):
            soles_text = soles_text[:-3] + "ún"  # veintiuno → veintiún
        soles_word = "sol" if entero == 1 else "soles"
        parts.append(f"{soles_text} {soles_word}")
    elif centavos == 0:
        parts.append("cero soles")

    if centavos > 0:
        cent_text = _int_to_words(centavos)
        if centavos == 1:
            cent_text = "un"
        elif cent_text.endswith(" uno"):
            cent_text = cent_text[:-4] + " un"
        elif cent_text.endswith("uno"):
            cent_text = cent_text[:-3] + "ún"
        cent_word = "céntimo" if centavos == 1 else "céntimos"
        if parts:
            parts.append(f"con {cent_text} {cent_word}")
        else:
            parts.append(f"{cent_text} {cent_word}")

    return " ".join(parts)


def numbers_to_spoken(text: str) -> str:
    """Convierte números y montos en un texto a su forma hablada HUMANA en
    español neutro — para que ElevenLabs no lo lea como robot.

    Ejemplos:
      - "S/ 5,274.01" → "cinco mil doscientos setenta y cuatro soles con un céntimo"
      - "S/ 400"      → "cuatrocientos soles"
      - "S/ 1"        → "un sol"
      - "S/ 0.50"     → "cincuenta céntimos"
      - "50%"         → "cincuenta por ciento"
      - "el bus k1r"  → "el bus k1r" (códigos alfanuméricos no se tocan)
    """
    # 1) Reemplazar montos con S/ (se convierten sin la moneda porque ElevenLabs
    #    diría "ese barra" si dejamos "S/")
    text = _MONTO_RE.sub(_replace_monto, text)

    # 2) Porcentajes: "50%" → "cincuenta por ciento"
    text = re.sub(
        r"(\d+)\s*%",
        lambda m: f"{_int_to_words(int(m.group(1)))} por ciento",
        text,
    )

    return text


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

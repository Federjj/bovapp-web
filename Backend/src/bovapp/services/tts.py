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


_MESES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def _replace_fecha_slash(m: re.Match) -> str:
    """'04/01' o '04/01/2026' → 'el 4 de enero [de 2026]'."""
    try:
        dia = int(m.group(1))
        mes = int(m.group(2))
        if not (1 <= dia <= 31 and 1 <= mes <= 12):
            return m.group(0)
        anio = m.group(3)
        base = f"el {_int_to_words(dia)} de {_MESES[mes]}"
        if anio:
            return f"{base} de {_int_to_words(int(anio))}"
        return base
    except (ValueError, IndexError):
        return m.group(0)


def _replace_fecha_iso(m: re.Match) -> str:
    """'2026-01-04' → 'el 4 de enero de 2026'."""
    try:
        anio = int(m.group(1))
        mes = int(m.group(2))
        dia = int(m.group(3))
        if not (1 <= dia <= 31 and 1 <= mes <= 12):
            return m.group(0)
        return (
            f"el {_int_to_words(dia)} de {_MESES[mes]} "
            f"de {_int_to_words(anio)}"
        )
    except (ValueError, IndexError):
        return m.group(0)


_FECHA_SLASH_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b")
_FECHA_ISO_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")


def numbers_to_spoken(text: str) -> str:
    """Convierte números y montos en un texto a su forma hablada HUMANA en
    español neutro — para que ElevenLabs no lo lea como robot.

    Ejemplos:
      - "S/ 5,274.01" → "cinco mil doscientos setenta y cuatro soles con un céntimo"
      - "S/ 400"      → "cuatrocientos soles"
      - "04/01"       → "el cuatro de enero"
      - "2026-01-04"  → "el cuatro de enero de dos mil veintiséis"
      - "50%"         → "cincuenta por ciento"
      - "el bus k1r"  → "el bus k1r" (códigos alfanuméricos no se tocan)
    """
    # 1) Fechas ISO PRIMERO (más específicas): "2026-01-04" → "el 4 de enero..."
    text = _FECHA_ISO_RE.sub(_replace_fecha_iso, text)

    # 2) Fechas con slash: "04/01" o "04/01/2026" → "el 4 de enero..."
    text = _FECHA_SLASH_RE.sub(_replace_fecha_slash, text)

    # 3) Montos con S/
    text = _MONTO_RE.sub(_replace_monto, text)

    # 4) Porcentajes: "50%" → "cincuenta por ciento"
    text = re.sub(
        r"(\d+)\s*%",
        lambda m: f"{_int_to_words(int(m.group(1)))} por ciento",
        text,
    )

    return text


def _is_separator_row(row: str) -> bool:
    """True si una línea markdown es la línea separadora de tabla ('|---|...|')."""
    stripped = row.strip().strip("|").strip()
    if not stripped:
        return False
    # Quitamos pipes intermedios y verificamos que solo queden guiones,
    # dos puntos y espacios (alineaciones: ---, :---, :---:, ---:).
    cleaned = stripped.replace("|", "").replace(":", "").replace("-", "")
    return cleaned.strip() == ""


def _flatten_table_row(row: str) -> str:
    """Convierte una fila de tabla markdown a texto plano separado por comas.

    '| 04/01/2026 | COMBUSTIBLE | S/ 1,215 |' → '04/01/2026, COMBUSTIBLE, S/ 1,215.'
    """
    cells = [c.strip() for c in row.strip().strip("|").split("|")]
    cells = [c for c in cells if c]
    if not cells:
        return ""
    return ", ".join(cells) + "."


def _strip_markdown_tables(text: str) -> str:
    """Detecta bloques de tabla markdown y los convierte a texto plano.

    Una tabla markdown es un bloque de líneas consecutivas que empiezan
    con '|'. La segunda línea suele ser '|---|---|...' (separator).
    Convertimos cada fila de datos a 'celda1, celda2, celda3.' y omitimos
    la separator. El header lo conservamos como texto plano también, así
    queda 'Fecha, Descripción, Monto. 04/01/2026, Combustible, ...'.
    """
    lines = text.split("\n")
    out: list[str] = []
    in_table = False
    for line in lines:
        is_table_line = line.lstrip().startswith("|") and line.count("|") >= 2
        if is_table_line:
            in_table = True
            if _is_separator_row(line):
                continue  # omitir |---|---|...
            flat = _flatten_table_row(line)
            if flat:
                out.append(flat)
        else:
            if in_table and line.strip() == "":
                # blank line after table → cerramos bloque pero no la
                # incluimos (evita doble newline feo)
                in_table = False
                continue
            in_table = False
            out.append(line)
    return "\n".join(out)


# Abreviaciones técnicas que ElevenLabs lee mal. La key es la abreviación
# (regex, case-insensitive), el value es cómo debería leerse.
# Las regex usan \b (word boundary) o sufijo de número para evitar falsos
# positivos en palabras que CONTIENEN la abreviación (ej. evitar matchear
# "gl" dentro de "ingles").
_ABREVIACIONES: list[tuple[str, str]] = [
    # Unidades de volumen detrás de un número (76GL → 76 galones)
    (r"(\d+)\s*GL\b", r"\1 galones"),
    (r"(\d+)\s*LT\b", r"\1 litros"),
    (r"(\d+)\s*LG\b", r"\1 litros"),  # capaz typo del LLM "LG" por "L"
    (r"(\d+)\s*ML\b", r"\1 mililitros"),
    (r"(\d+)\s*KG\b", r"\1 kilos"),
    (r"(\d+)\s*M\b",  r"\1 metros"),
    (r"(\d+)\s*KM\b", r"\1 kilómetros"),
    # Sticker mal escrito
    (r"\bSTKER\b", "sticker"),
    (r"\bSTICK\b", "sticker"),
    # Otras comunes
    (r"\bDOC\b", "documento"),
    (r"\bAPROX\b", "aproximadamente"),
    (r"\bETC\b", "etcétera"),
    # Categorías típicas que aparecen en el log
    (r"\bSOAT\b", "soat"),  # lowercase para que no lo deletree
]

# Palabras que NO queremos bajar a minúsculas (siglas comunes, etc.)
# Por ahora no es necesario — bajamos TODO lo que esté en mayúsculas y
# tenga > 3 letras, asumiendo que son "descripciones gritadas" del log.


def _normalize_caps(text: str) -> str:
    """Pasa a minúsculas las palabras escritas TODO EN MAYÚSCULAS de 4+
    letras. ElevenLabs lee 'COMBUSTIBLE' como 'COM-BUS-TI-BLE' con énfasis
    raro; en minúsculas suena natural.

    Conservamos palabras de 1-3 letras (siglas como P2R, K1R, G5S que SÍ
    queremos que se mantengan)."""
    def repl(m: re.Match) -> str:
        word = m.group(0)
        if len(word) >= 4:
            # Capitalizar primera letra solo si está al inicio de frase.
            # Para simplicidad bajamos todo a minúsculas — la TTS no hace
            # diferencia entre "combustible" y "Combustible" sonido-wise.
            return word.lower()
        return word
    return re.sub(r"\b[A-ZÁÉÍÓÚÑ]{2,}\b", repl, text)


def humanize_for_voice(text: str) -> str:
    """Transforma un texto markdown-ish a una versión HABLADA conversacional.

    Esta es la versión que ve el usuario del asistente rápido por voz Y la
    que lee ElevenLabs. Limpia formato que sonaría a robot:

      - Convierte TABLAS markdown ('| col | col |') a 'col1, col2.'
      - Quita guiones de inicio de listas ("- ítem" → "ítem")
      - Expande abreviaciones técnicas (76GL → 76 galones, STKER → sticker)
      - Baja a minúsculas palabras EN MAYÚSCULAS (COMBUSTIBLE → combustible)
      - Aplana saltos de línea múltiples a punto-espacio
      - Quita asteriscos de markdown (**bold** → bold)
      - Reemplaza ":" con "," al final de líneas tipo "Total:"

    Pensado para el quick_mode del asistente rápido por voz. NO se aplica
    al chat web (la web tiene markdown renderer y los guiones se ven bien).
    """
    # 1) Tablas markdown PRIMERO (antes de tocar pipes o saltos de línea)
    text = _strip_markdown_tables(text)

    # 2) Expandir abreviaciones técnicas (76GL → 76 galones, etc.)
    for pattern, replacement in _ABREVIACIONES:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    # 3) Bajar a minúsculas palabras en MAYÚSCULAS de 4+ letras
    text = _normalize_caps(text)

    # Asteriscos de markdown
    text = re.sub(r"\*+", "", text)

    # Guiones al inicio de líneas (listas): "- algo" → "algo"
    text = re.sub(r"^[\s]*[-•]\s*", "", text, flags=re.MULTILINE)

    # "Día 1 — algo" → "Día 1, algo" (em dash y en dash a coma para pausa)
    text = re.sub(r"\s*[—–]\s*", ", ", text)

    # "Total:" o "Ganancia bruta:" al final de línea → coma para que fluya
    # ("Total: S/ 100" → "Total, cien soles")
    text = re.sub(r":(\s*\n)", r",\1", text)
    text = re.sub(r":(\s+(?=[A-ZÁÉÍÓÚÑa-záéíóúñ0-9]))", r",\1", text)

    # Pipes residuales (por si quedan fuera de bloques de tabla)
    text = text.replace("|", ",")

    # Saltos de línea múltiples a punto + espacio para que el TTS haga pausa
    text = re.sub(r"\n+", ". ", text)

    # Espacios múltiples
    text = re.sub(r" +", " ", text)
    # Comas duplicadas que pueden quedar del cleanup
    text = re.sub(r",[,\s]*,", ", ", text)
    # Puntos repetidos a uno solo
    text = re.sub(r"\.\s*\.+", ".", text)
    # ". ," → ". "
    text = re.sub(r"\.\s*,", ".", text)

    return text.strip()


async def synthesize(
    text: str,
    *,
    voice_id: str | None = None,
    model: str | None = None,
    output_format: str = "mp3_44100_128",
    speed: float = 1.0,
) -> bytes:
    """Genera audio MP3 con ElevenLabs TTS.

    `output_format` opciones: mp3_44100_128 (default), mp3_22050_32, pcm_16000, etc.

    `speed` controla la velocidad de habla. Rango oficial de ElevenLabs: 0.7
    (lento) → 1.0 (normal) → 1.2 (rápido). Pasarse de 1.2 hace que la voz
    suene como chipmunk; bajar de 0.7 que arrastre las palabras. Para el
    asistente rápido por voz pasamos 1.15 que se siente ágil sin perder
    naturalidad.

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

    # Clamp del speed al rango permitido por ElevenLabs.
    safe_speed = max(0.7, min(1.2, speed))

    voice_settings = {**_DEFAULT_VOICE_SETTINGS, "speed": safe_speed}

    url = f"{_ELEVENLABS_BASE}/text-to-speech/{vid}"
    params = {"output_format": output_format}
    payload = {
        "text": text,
        "model_id": mid,
        "voice_settings": voice_settings,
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

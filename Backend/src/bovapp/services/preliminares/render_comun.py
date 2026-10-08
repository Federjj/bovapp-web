"""Utilidades de texto y fuentes que comparten los formatos del PDF.

- `texto_pdf`: deja el texto solo con caracteres de Latin-1 (los que dibujan
  las fuentes base 14) y cambia los signos tipográficos por su equivalente.
- `fuente` y `ancho`: métricas de las fuentes que usan los formatos. Las base
  14 de PyMuPDF (`helv`, `hebo`, `heit`, `cobo`) vienen con la librería; las
  Bitstream Vera (`vera`, `verabd`) se empaquetan en `fuentes/` con su
  licencia y se leen con `importlib.resources`.
- `partir_lineas`: ajuste de línea por palabras (y después de un guion).
- `ErrorDiagramacion`: el contenido no entra en el formato.
"""
from __future__ import annotations

import re
import unicodedata
from functools import cache
from importlib import resources

try:  # PyMuPDF >= 1.24 expone `pymupdf`; las versiones viejas solo `fitz`.
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

# Fuentes TrueType empaquetadas (nombre interno -> archivo en `fuentes/`).
FUENTES_TTF = {
    "vera": "Vera.ttf",  # Bitstream Vera Sans (sustituto libre de Verdana)
    "verabd": "VeraBd.ttf",  # Bitstream Vera Sans Bold (sustituto de Verdana Bold)
}


class ErrorDiagramacion(ValueError):
    """El contenido no entra en el formato (ni siquiera repartido en páginas)."""


# Signos frecuentes fuera de Latin-1 (los ponen los teclados de los celulares,
# los procesadores de texto y los modelos de lenguaje) -> equivalente simple.
_EQUIVALENTES = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
    "\u2015": "-", "\u2212": "-",
    "\u2026": "...", "\u2022": "-", "\u20ac": "EUR",
    "\u00a0": " ", "\u2007": " ", "\u2009": " ", "\u202f": " ", "\t": " ",
    "\u00ad": None, "\u200b": None, "\u200c": None, "\u200d": None, "\ufeff": None,
})


def _es_latin1_visible(c: str) -> bool:
    return " " <= c <= "~" or "\u00a1" <= c <= "\u00ff" or c == "\n"


# Lo mismo que `_es_latin1_visible`, para revisar una cadena entera de una vez.
_RE_NO_VISIBLE = re.compile("[^\n\x20-\x7e\u00a1-\u00ff]")


# Partes de un emoji que no se ven solas: lo que sigue a un "unidor" (ZWJ) en
# una secuencia (familia, profesiones) y la segunda letra de una bandera.
_RE_EMOJI_UNIDO = re.compile("\u200d[^\x00-\xff]")
_RE_BANDERA = re.compile("([\U0001f1e6-\U0001f1ff])[\U0001f1e6-\U0001f1ff]")


def _es_modificador(c: str) -> bool:
    """Marcas que se combinan con el carácter anterior y no se dibujan aparte.

    Tildes que NFC no pudo unir, el selector de variante del emoji (U+FE0F),
    los tonos de piel (U+1F3FB..U+1F3FF) y las etiquetas de las banderas.
    """
    return (unicodedata.category(c).startswith("M")
            or "\U0001f3fb" <= c <= "\U0001f3ff" or "\U000e0020" <= c <= "\U000e007f")


def texto_pdf(texto: str) -> str:
    """Deja el texto solo con caracteres que las fuentes base 14 dibujan bien.

    - Une las tildes escritas aparte (forma NFC): "a" + tilde -> "á".
    - Cambia comillas tipográficas, rayas, puntos suspensivos, viñetas, el
      euro y los espacios especiales por su equivalente simple. El espacio
      duro (NBSP) pasa a espacio normal: en Vera mide como una cifra.
    - Lo que quede fuera de Latin-1 se intenta sin su tilde ("ő" -> "o") y, si
      no se puede, se cambia por "?": un emoji es un solo "?", aunque lleve
      tono de piel, selector de variante o sea una secuencia (familia,
      bandera). Los caracteres de control se quitan.
    """
    if not texto:
        return texto
    limpio = unicodedata.normalize("NFC", texto)
    if not limpio.isascii():
        limpio = _RE_BANDERA.sub(r"\1", _RE_EMOJI_UNIDO.sub("", limpio))
    limpio = limpio.translate(_EQUIVALENTES)
    if not _RE_NO_VISIBLE.search(limpio):
        return limpio
    salida = []
    for c in limpio:
        if _es_latin1_visible(c):
            salida.append(c)
            continue
        if unicodedata.category(c).startswith("C") or _es_modificador(c):
            continue
        base = "".join(
            b for b in unicodedata.normalize("NFKD", c) if not unicodedata.combining(b)
        )
        salida.append(base if base and all(_es_latin1_visible(b) for b in base) else "?")
    return "".join(salida)


# ───────────────────────────── fuentes ─────────────────────────────


@cache
def bytes_fuente(nombre: str) -> bytes:
    """Contenido del archivo .ttf de una fuente empaquetada (`vera`, `verabd`)."""
    archivo = FUENTES_TTF[nombre]
    return resources.files(__package__).joinpath("fuentes", archivo).read_bytes()


@cache
def fuente(nombre: str) -> pymupdf.Font:
    """Fuente para medir textos: base 14 de PyMuPDF o una TrueType empaquetada."""
    if nombre in FUENTES_TTF:
        return pymupdf.Font(fontbuffer=bytes_fuente(nombre))
    return pymupdf.Font(nombre)


@cache
def _avance(nombre_fuente: str, caracter: str) -> float:
    """Avance de un carácter con la fuente a tamaño 1 (`Font.glyph_advance`)."""
    return fuente(nombre_fuente).glyph_advance(ord(caracter))


def ancho(texto: str, nombre_fuente: str, tam: float) -> float:
    """Ancho del texto en puntos con las métricas de la fuente.

    Hace la misma cuenta que `Font.text_length` (suma los avances de cada
    carácter, en orden, y multiplica por el tamaño: PyMuPDF no aplica
    interletraje), pero con el avance de cada carácter guardado: el ajuste de
    línea mide miles de cadenas y `text_length` consulta la fuente carácter
    por carácter cada vez (era casi todo el tiempo del diagramado). No se usa
    `pymupdf.get_text_length`, que mide mal las cadenas con letras acentuadas.
    """
    total = 0.0
    for caracter in texto_pdf(texto):
        total += _avance(nombre_fuente, caracter)
    return total * tam


# ───────────────────────────── ajuste de línea ─────────────────────────────


def _cortar_duro(palabra: str, nombre_fuente: str, tam: float,
                 ancho_max: float) -> tuple[str, str]:
    """Parte una palabra que no entra ni sola en una línea (por caracteres)."""
    k = 1
    while k < len(palabra) and ancho(palabra[: k + 1], nombre_fuente, tam) <= ancho_max:
        k += 1
    return palabra[:k], palabra[k:]


def _piezas_guion(palabra: str) -> list[str]:
    """`"CAJAMARCA-CAJAMARCA-X"` -> `["CAJAMARCA-", "CAJAMARCA-", "X"]`."""
    return re.findall(r"[^-]*-|[^-]+", palabra) or [palabra]


def partir_lineas(texto: str, nombre_fuente: str, tam: float, ancho_max: float) -> list[str]:
    """Ajuste de línea por palabras; si una palabra no entra, se corta tras un guion.

    Reproduce el ajuste de los originales ("CAJAMARCA-CAJAMARCA-" /
    "CAJAMARCA", "K1R-" / "417"). Respeta los saltos de línea explícitos del
    texto. Las líneas salen ya limpias con `texto_pdf`.
    """
    lineas: list[str] = []
    for parrafo in texto_pdf(texto or "").splitlines() or [""]:
        palabras = parrafo.split()
        if not palabras:
            lineas.append("")
            continue
        actual = ""
        for palabra in palabras:
            candidato = f"{actual} {palabra}" if actual else palabra
            if ancho(candidato, nombre_fuente, tam) <= ancho_max:
                actual = candidato
                continue
            if actual:
                piezas = _piezas_guion(palabra)
                usadas = 0
                for j in range(1, len(piezas)):
                    prefijo = "".join(piezas[:j])
                    if ancho(f"{actual} {prefijo}", nombre_fuente, tam) <= ancho_max:
                        usadas = j
                    else:
                        break
                if usadas:
                    lineas.append(f"{actual} {''.join(piezas[:usadas])}")
                    palabra = "".join(piezas[usadas:])
                else:
                    lineas.append(actual)
                actual = ""
            # La palabra (o lo que queda de ella) empieza una línea nueva.
            while ancho(palabra, nombre_fuente, tam) > ancho_max:
                piezas = _piezas_guion(palabra)
                usadas = 0
                for j in range(1, len(piezas)):
                    if ancho("".join(piezas[:j]), nombre_fuente, tam) <= ancho_max:
                        usadas = j
                    else:
                        break
                if usadas:
                    lineas.append("".join(piezas[:usadas]))
                    palabra = "".join(piezas[usadas:])
                else:
                    cabeza, palabra = _cortar_duro(palabra, nombre_fuente, tam, ancho_max)
                    lineas.append(cabeza)
            actual = palabra
        lineas.append(actual)
    return lineas

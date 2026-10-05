"""Helpers PUROS para mover un archivo entre Facturas y Documentos.

Sin BD ni I/O (solo stdlib), así se prueban sin levantar la app
(ver tests/test_reclassify.py). Los usan:
  - POST /api/invoices/from-document/{id}          (Documento → Factura)
  - POST /api/library/documents/from-invoice/{id}  (Factura → Documento)
  - GET  /api/library/locate                       (nombre visible de una factura)

Al mover, los bytes NO cambian (mismo sha256), así que el archivo se puede
ubicar después aunque lo hayan movido desde la web o desde el celular.
"""
from __future__ import annotations

import re

# Largo máximo de `Document.name` (String(200)).
DOCUMENT_NAME_MAX = 200
# Largo máximo de `Invoice.original_filename` (String(255)).
INVOICE_FILENAME_MAX = 255

# Nombres autogenerados que NO sirven como nombre de documento: el
# `factura_{timestamp}.pdf` del celular, `IMG_20260927123456.jpg`, `scan-123456`...
_AUTO_NAME_RE = re.compile(
    r"^(factura|comprobante|image|img|scan|escaneo)?[_-]?[0-9]{6,}$",
    re.IGNORECASE,
)

# Extensiones que el módulo Facturas sabe leer (foto, PDF o XML SUNAT).
INVOICE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp", "heic", "pdf", "xml"})
_XML_MIMES = frozenset({"application/xml", "text/xml"})


def _collapse_spaces(value: str | None) -> str:
    """Quita saltos de línea y espacios repetidos (típico en datos del OCR)."""
    return " ".join((value or "").split())


def _filename_stem(filename: str | None) -> str:
    """Nombre del archivo sin carpeta ni extensión: 'a/SOAT K1R.pdf' → 'SOAT K1R'.

    Un archivo tipo '.pdf' (solo extensión) no tiene nombre → ''."""
    if not filename:
        return ""
    base = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    stem, dot, _ext = base.rpartition(".")
    if not dot:
        return base
    return stem.strip()


def _file_extension(filename: str | None) -> str:
    if not filename:
        return ""
    base = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    stem, dot, ext = base.rpartition(".")
    if not dot or not stem:
        return ""
    return ext.strip().lower()


def document_name_from_invoice(
    original_filename: str | None,
    emisor: str | None,
    serie: str | None,
    numero: str | None,
    invoice_id: int,
) -> str:
    """Nombre para el Documento que nace de una factura.

    - Si el archivo tenía un nombre puesto por el usuario ('SOAT K1R.pdf'),
      se respeta ('SOAT K1R').
    - Si el nombre está vacío o es autogenerado ('factura_1727461234567.pdf'),
      se arma con los datos del comprobante: '{emisor} {serie}-{numero}'
      ('GRIFO SAC F001-123'), sin las partes que falten.
    - Si no hay ni serie ni número: 'Comprobante #{id}'.
    """
    stem = _filename_stem(original_filename)
    if stem and not _AUTO_NAME_RE.match(stem):
        return stem[:DOCUMENT_NAME_MAX].strip()

    serie_c = _collapse_spaces(serie)
    numero_c = _collapse_spaces(numero)
    ident = "-".join(p for p in (serie_c, numero_c) if p)
    if not ident:
        return f"Comprobante #{invoice_id}"
    emisor_c = _collapse_spaces(emisor) or "Comprobante"
    return f"{emisor_c} {ident}".strip()[:DOCUMENT_NAME_MAX].strip()


def invoice_filename_from_document(name: str, extension: str) -> str:
    """`original_filename` de la factura que nace de un documento:
    '{nombre}.{ext}' (máx. 255). Así el nombre sobrevive si después se
    devuelve a Documentos. Si hay que recortar, se recorta el nombre y se
    conserva la extensión."""
    # "/" y "\\" se leerían como carpetas al sacar el nombre del archivo
    # ("RT 15/03/2026.pdf" → "2026"): se cambian por "-".
    clean_name = (name or "").replace("/", "-").replace("\\", "-").strip() or "documento"
    ext = (extension or "").strip().lstrip(".").lower()
    if not ext:
        return clean_name[:INVOICE_FILENAME_MAX]
    room = max(1, INVOICE_FILENAME_MAX - len(ext) - 1)
    return f"{clean_name[:room].rstrip() or 'documento'}.{ext}"[:INVOICE_FILENAME_MAX]


def is_invoice_compatible(mime: str | None, filename: str | None) -> bool:
    """True si el archivo se puede pasar a Facturas (foto, PDF o XML)."""
    mime_c = (mime or "").strip().lower()
    if mime_c.startswith("image/"):
        return True
    if mime_c == "application/pdf" or mime_c in _XML_MIMES:
        return True
    return _file_extension(filename) in INVOICE_EXTENSIONS


def invoice_display_name(
    emisor: str | None,
    serie: str | None,
    numero: str | None,
    original_filename: str | None,
) -> str | None:
    """Nombre visible de una factura: '{emisor} {serie}-{numero}' con lo que
    haya; si no hay datos del comprobante, el nombre del archivo."""
    ident = "-".join(p for p in (_collapse_spaces(serie), _collapse_spaces(numero)) if p)
    label = " ".join(p for p in (_collapse_spaces(emisor), ident) if p)
    if label:
        return label
    return (original_filename or "").strip() or None

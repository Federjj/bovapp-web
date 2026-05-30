"""Storage de documentos (Fase 10.1).

Diferencia con `pdf_uploads`:
  - `pdf_uploads` guarda en `/tmp` con TTL 1h (uploads temporales del chat).
  - `documents_storage` guarda en `/app/data/documents/{user_id}/{id}.{ext}`
    SIN expirar — son los documentos persistentes del módulo "Documentos".

Reutilizamos los extractores de texto de `pdf_uploads` para no duplicar lógica:
  - PDF/DOCX/PPTX/XLSX/XML → texto extraído al subir (cache en BD).
  - Imagen → no se extrae texto al subir; Sia usa Vision on-demand (Fase 10.3).
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Disco persistente, dentro del volumen /app/data del container. NO expira.
DOCUMENTS_BASE = Path("/app/data/documents")
DOCUMENTS_BASE.mkdir(parents=True, exist_ok=True)

# Extensiones de imagen que NO procesamos al subir (Vision se hace después).
_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "heic", "heif", "gif", "bmp"}


def save_document_file(
    *, user_id: str, document_id: int, content: bytes, extension: str
) -> str:
    """Guarda el archivo original y devuelve el path RELATIVO a DOCUMENTS_BASE
    (ej. "{user_id}/123.pdf"). El path absoluto se construye con
    `DOCUMENTS_BASE / rel_path`."""
    user_dir = DOCUMENTS_BASE / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    safe_ext = (extension or "bin").lstrip(".").lower()
    rel_path = f"{user_id}/{document_id}.{safe_ext}"
    (DOCUMENTS_BASE / rel_path).write_bytes(content)
    return rel_path


def get_document_file_path(rel_path: str) -> Path:
    """Path absoluto a un archivo de documento dado el rel_path persistido."""
    return DOCUMENTS_BASE / rel_path


def delete_document_file(rel_path: str) -> bool:
    """Borra el archivo del disco. True si existía."""
    abs_path = DOCUMENTS_BASE / rel_path
    if abs_path.exists():
        abs_path.unlink(missing_ok=True)
        return True
    return False


def normalize_extension(filename: str, mime: str | None = None) -> str:
    """Normaliza la extensión a una palabra simple (pdf, docx, jpg, etc.). Sin
    el punto. Si no se reconoce, usa "bin"."""
    ext = (Path(filename).suffix or "").lstrip(".").lower()
    if ext:
        return ext
    # Fallback por MIME
    mime_map = {
        "application/pdf": "pdf",
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
        "application/xml": "xml",
        "text/xml": "xml",
    }
    return mime_map.get((mime or "").lower(), "bin")


def extract_text_from_document(content: bytes, *, extension: str) -> str | None:
    """Extrae texto del archivo según su tipo. Usa los extractores de
    `pdf_uploads`. Devuelve None para imágenes (Sia hace Vision al leerlas)
    o si la extracción falla por cualquier razón."""
    ext = extension.lower().lstrip(".")
    if ext in _IMAGE_EXTS:
        return None

    # Mapeo a los extractors de pdf_uploads
    from bovapp.services.pdf_uploads import (
        _extract_text_docx,
        _extract_text_pdf,
        _extract_text_pptx,
        _extract_text_xlsx,
        _extract_text_xml,
        UploadError,
    )

    extractor_map = {
        "pdf": _extract_text_pdf,
        "docx": _extract_text_docx,
        "pptx": _extract_text_pptx,
        "xlsx": _extract_text_xlsx,
        "xlsm": _extract_text_xlsx,
        "xls": _extract_text_xlsx,
        "xml": _extract_text_xml,
    }
    extractor = extractor_map.get(ext)
    if extractor is None:
        return None
    try:
        pages_text, _ = extractor(content)
        # Concatenar con separador legible entre páginas/slides/hojas
        return "\n\n".join(p for p in pages_text if p and p.strip()).strip() or None
    except UploadError as exc:
        logger.warning("No pude extraer texto del documento (%s): %s", ext, exc)
        return None
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Error inesperado extrayendo texto del documento (%s): %s", ext, exc
        )
        return None


# Tope de tamaño de archivos del módulo Documentos. Igual que facturas (15 MB):
# documentos típicos (PDFs escaneados, fotos de cédulas/cartillas/contratos)
# entran sin problema.
DOCUMENT_MAX_BYTES = 15 * 1024 * 1024

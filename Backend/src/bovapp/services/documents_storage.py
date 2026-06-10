"""Storage de documentos (Fase 10.1, migrado a object_storage en Fase 16).

Diferencia con `pdf_uploads`:
  - `pdf_uploads` guarda en `/tmp` con TTL 1h (uploads temporales del chat).
  - `documents_storage` guarda en el object storage configurado (R2 en prod,
    disco local en dev) bajo la key `documents/{user_id}/{id}.{ext}`. NO expira.

Reutilizamos los extractores de texto de `pdf_uploads` para no duplicar lógica:
  - PDF/DOCX/PPTX/XLSX/XML → texto extraído al subir (cache en BD).
  - Imagen → no se extrae texto al subir; Sia usa Vision on-demand (Fase 10.3).

API (async):
  - save_document_file → guarda y devuelve rel_path = "{user_id}/{id}.{ext}"
  - read_document_bytes / stream_document → lee
  - delete_document_file → borra
  - checkout_document_file → context manager con Path local (LibreOffice etc.)
"""
from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import AsyncIterator

from bovapp.services import object_storage

logger = logging.getLogger(__name__)

# Prefijo en el bucket — separa documentos del usuario de otros dominios
# (invoices, business_assets, previews). La key completa es:
#   documents/{user_id}/{document_id}.{ext}
_KEY_PREFIX = "documents"

# Extensiones de imagen que NO procesamos al subir (Vision se hace después).
_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "heic", "heif", "gif", "bmp"}


def _key(rel_path: str) -> str:
    """Construye la key final del object storage. rel_path es lo que vive en BD
    (`{user_id}/{id}.{ext}`)."""
    return f"{_KEY_PREFIX}/{rel_path}"


async def save_document_file(
    *, user_id: str, document_id: int, content: bytes, extension: str
) -> str:
    """Guarda el archivo original y devuelve el path RELATIVO (sin prefijo de
    backend) — el formato es "{user_id}/{document_id}.{ext}" y es lo que se
    persiste en la columna `Document.file_path`."""
    safe_ext = (extension or "bin").lstrip(".").lower()
    rel_path = f"{user_id}/{document_id}.{safe_ext}"
    content_type, _ = mimetypes.guess_type(f"x.{safe_ext}")
    await object_storage.put_bytes(
        _key(rel_path),
        content,
        content_type=content_type or "application/octet-stream",
    )
    return rel_path


async def read_document_bytes(rel_path: str) -> bytes:
    """Devuelve el contenido completo del archivo. Lanza FileNotFoundError
    si no existe."""
    return await object_storage.get_bytes(_key(rel_path))


async def stream_document(rel_path: str) -> AsyncIterator[bytes]:
    """Generator async de chunks — para `StreamingResponse`."""
    return await object_storage.stream(_key(rel_path))


async def delete_document_file(rel_path: str) -> bool:
    """Borra el archivo. True si existía."""
    return await object_storage.delete(_key(rel_path))


def checkout_document_file(rel_path: str):
    """Context manager async que entrega un Path local al archivo. En local
    backend devuelve el path real (zero copy); en R2 descarga a /tmp y limpia
    al salir.

    Uso (LibreOffice, Playwright, PyMuPDF que toman archivos del FS):
        async with checkout_document_file(doc.file_path) as path:
            subprocess.run(["soffice", str(path), ...])
    """
    return object_storage.checkout(_key(rel_path))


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


# Cantidad MÁXIMA de páginas a OCR-ear con Vision en un PDF escaneado. Para
# autoextract de fechas (RT, SOAT) con 3 páginas ya alcanza — la última página
# de un certificado es donde van las firmas y fecha de próxima inspección.
_VISION_MAX_PAGES = 3


async def ocr_pdf_with_vision(content: bytes) -> str | None:
    """OCR de un PDF escaneado usando GPT-4o Vision.

    Para PDFs donde `_extract_text_pdf` no devuelve texto (típicamente RT,
    SOAT escaneados, fotos de carnés). Rasterizamos las primeras N páginas
    con PyMuPDF (fitz) y las mandamos a Vision con instrucción de OCR.

    Devuelve el texto extraído (concatenado por páginas) o None si falla.
    Es CARO — solo llamar cuando el extractor digital ya falló.
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.warning("OCR Vision: PyMuPDF (fitz) no está instalado")
        return None

    try:
        pdf = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR Vision: no pude abrir PDF: %s", exc)
        return None

    try:
        total_pages = len(pdf)
        pages_to_ocr = min(total_pages, _VISION_MAX_PAGES)
        if pages_to_ocr == 0:
            return None

        # Rasterizar a PNG (2x scale para legibilidad sin explotar tokens)
        page_images: list[bytes] = []
        for i in range(pages_to_ocr):
            try:
                page = pdf.load_page(i)
                pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
                page_images.append(pix.tobytes("png"))
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "OCR Vision: fallo rasterizando página %d: %s", i + 1, exc
                )
    finally:
        pdf.close()

    if not page_images:
        return None

    # OCR con Vision — en paralelo para todas las páginas
    import asyncio
    import base64

    from bovapp.services.llm_clients import LLMError, openai_client

    async def ocr_page(img_bytes: bytes, page_idx: int) -> str:
        b64 = base64.b64encode(img_bytes).decode("ascii")
        try:
            response = await openai_client().chat(
                model="gpt-4o",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Transcribí TODO el texto que veas en esta "
                                    "página de documento. Mantené el orden de "
                                    "lectura natural (arriba a abajo, izquierda "
                                    "a derecha). Para tablas, incluí las "
                                    "etiquetas y los valores. Para fechas, "
                                    "transcribilas exactamente como aparecen. "
                                    "NO interpretes, NO resumas, solo "
                                    "transcribí literal."
                                ),
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{b64}",
                                    "detail": "high",
                                },
                            },
                        ],
                    }
                ],
                temperature=0.0,
                max_tokens=4000,  # ↑ era 2000. Páginas con mucho texto (contratos
                                  # largos) necesitaban más espacio.
            )
        except LLMError as exc:
            logger.warning("OCR Vision: fallo en página %d: %s", page_idx, exc)
            return ""
        return (response["choices"][0]["message"].get("content") or "").strip()

    try:
        page_texts = await asyncio.gather(
            *(ocr_page(b, i + 1) for i, b in enumerate(page_images))
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR Vision: error general en gather: %s", exc)
        return None

    combined = "\n\n".join(
        f"=== Página {i + 1} ===\n{t}" for i, t in enumerate(page_texts) if t.strip()
    ).strip()
    if total_pages > _VISION_MAX_PAGES:
        combined += (
            f"\n\n[OCR limitado a las primeras {_VISION_MAX_PAGES} páginas "
            f"de {total_pages} para acotar costos.]"
        )
    return combined or None


# Tope de tamaño de archivos del módulo Documentos. Igual que facturas (15 MB):
# documentos típicos (PDFs escaneados, fotos de cédulas/cartillas/contratos)
# entran sin problema.
DOCUMENT_MAX_BYTES = 15 * 1024 * 1024

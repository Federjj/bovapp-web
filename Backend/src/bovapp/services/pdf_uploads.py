"""Storage temporal de archivos subidos por el usuario para procesarlos con el LLM.

Aunque el módulo se llama `pdf_uploads` por razones históricas (al principio
solo aceptaba PDFs), ahora soporta múltiples formatos:
  - PDF (con PyMuPDF)
  - DOCX (con python-docx)
  - PPTX (con python-pptx)
  - XLSX / XLSM (con openpyxl)
  - XML (parser nativo de Python)

Para cada formato extraemos el TEXTO y lo guardamos junto a la metadata, así
el LLM puede leerlo via la tool `analyze_uploaded_pdf` sin importar el formato
original. El campo `pages_text` tiene semántica distinta según el tipo:
  - PDF: una entry por página
  - DOCX: una entry global (texto completo del documento)
  - PPTX: una entry por slide
  - XLSX: una entry por sheet
  - XML: una entry global con árbol formateado

Flujo:
  1. Usuario sube archivo vía POST /api/uploads/pdf (multipart).
  2. Guardamos los bytes en `UPLOAD_DIR/{file_id}.{ext}` y la metadata
     extraída en `UPLOAD_DIR/{file_id}.json`.
  3. El frontend pasa `file_id` al chat WS junto con el mensaje.
  4. El LLM lee el texto via la tool y decide qué hacer con él.

Cleanup:
  Cada upload purga archivos > TTL_SECONDS.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any, Literal

logger = logging.getLogger(__name__)

# Configuración
UPLOAD_DIR = Path("/tmp/bovapp_uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

TTL_SECONDS = 60 * 60  # 1 hora
MAX_BYTES = 10 * 1024 * 1024  # 10 MB

# Tipos de archivo soportados. La tupla (mime, ext, label) la usamos para
# validar uploads y para nombrar files en disco.
FileType = Literal["pdf", "docx", "pptx", "xlsx", "xml", "image"]

ALLOWED_MIMES: dict[str, FileType] = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-excel.sheet.macroEnabled.12": "xlsx",  # .xlsm con macros
    "application/vnd.ms-excel": "xlsx",  # legacy .xls (lo tratamos igual)
    "text/xml": "xml",
    "application/xml": "xml",
    # Imágenes: el contenido lo lee GPT-4o Vision desde la tool de análisis.
    "image/jpeg": "image",
    "image/png": "image",
    "image/webp": "image",
    "image/heic": "image",
    "image/heif": "image",
    "image/gif": "image",
    "image/bmp": "image",
}

# Para que el endpoint te avise qué soporta cuando rechazas un tipo.
SUPPORTED_LABEL = "PDF, DOCX, PPTX, XLSX/XLSM, XML o imagen (JPG/PNG/WebP/HEIC)"

# Para compat con código viejo que importa ALLOWED_MIME (singular)
ALLOWED_MIME = "application/pdf"

# Mapeo file_type → extensión en disco
_FILE_EXT: dict[FileType, str] = {
    "pdf": "pdf",
    "docx": "docx",
    "pptx": "pptx",
    "xlsx": "xlsx",
    "xml": "xml",
    # Para imágenes guardamos siempre como .bin y el filename original lleva
    # la extensión real — la tool de análisis usa el filename para el MIME.
    "image": "bin",
}


class UploadError(Exception):
    """Error al procesar un upload."""


@dataclass(slots=True)
class UploadMetadata:
    """Metadata persistida junto al archivo en `{file_id}.json`."""

    file_id: str
    original_name: str
    size_bytes: int
    pages: int  # # de páginas/slides/sheets/etc. Para DOCX/XML siempre 1.
    created_at: float
    pages_text: list[str]
    # Tipo del archivo. Por compat con metadata vieja (que no tenía este campo)
    # usamos field(default="pdf") — los uploads viejos quedan como pdf.
    file_type: FileType = field(default="pdf")

    @property
    def expires_at(self) -> float:
        return self.created_at + TTL_SECONDS

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    @property
    def full_text(self) -> str:
        """Texto completo con separadores entre páginas/secciones.

        La etiqueta del separador se adapta al tipo de archivo para que el
        LLM tenga contexto (Página/Slide/Hoja/etc.).
        """
        label = {
            "pdf": "Página",
            "docx": "Sección",
            "pptx": "Slide",
            "xlsx": "Hoja",
            "xml": "Bloque",
        }.get(self.file_type, "Sección")
        sep = f"\n\n--- {label} {{n}} ---\n\n"
        return "".join(
            sep.format(n=i + 1) + t for i, t in enumerate(self.pages_text)
        ).strip()

    def to_dict(self, *, include_text: bool = True) -> dict[str, Any]:
        d = asdict(self)
        if not include_text:
            d.pop("pages_text", None)
        return d


# ============================== Storage ==============================


def _file_path(file_id: str, file_type: FileType) -> Path:
    """Path al archivo binario en disco. Soporta extensiones por tipo."""
    return UPLOAD_DIR / f"{file_id}.{_FILE_EXT[file_type]}"


def _meta_path(file_id: str) -> Path:
    return UPLOAD_DIR / f"{file_id}.json"


def _pdf_path(file_id: str) -> Path:
    """Compat: viejos call sites buscan {file_id}.pdf — lo dejamos."""
    return _file_path(file_id, "pdf")


def _cleanup_expired() -> int:
    """Borra archivos cuyo timestamp supera TTL_SECONDS."""
    now = time.time()
    cutoff = now - TTL_SECONDS
    deleted = 0
    try:
        for entry in UPLOAD_DIR.iterdir():
            try:
                if entry.stat().st_mtime < cutoff:
                    entry.unlink(missing_ok=True)
                    deleted += 1
            except OSError:
                continue
    except OSError as exc:
        logger.warning("Cleanup falló: %s", exc)
    return deleted


# ============================== Extracción de texto ==============================


def _extract_text_pdf(content: bytes) -> tuple[list[str], int]:
    """PDF → lista de strings, uno por página."""
    import fitz  # PyMuPDF (lazy)

    try:
        pdf = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise UploadError(f"PDF inválido o corrupto: {exc}") from exc

    try:
        pages_text: list[str] = []
        for page in pdf:
            try:
                pages_text.append(page.get_text("text") or "")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Falla extrayendo texto de página: %s", exc)
                pages_text.append("")
        return pages_text, len(pdf)
    finally:
        pdf.close()


def _extract_text_docx(content: bytes) -> tuple[list[str], int]:
    """DOCX → lista de un solo string con todo el documento.

    Recorre párrafos + tablas. Headers/footers se ignoran porque típicamente
    contienen letterhead/branding (no contenido relevante para el LLM).
    """
    from docx import Document

    try:
        doc = Document(BytesIO(content))
    except Exception as exc:
        raise UploadError(f"DOCX inválido o corrupto: {exc}") from exc

    lines: list[str] = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)
    # Tablas: cada celda en una línea separada por |
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    full_text = "\n".join(lines).strip()
    return [full_text], 1


def _extract_text_pptx(content: bytes) -> tuple[list[str], int]:
    """PPTX → lista de strings, una por slide."""
    from pptx import Presentation

    try:
        pres = Presentation(BytesIO(content))
    except Exception as exc:
        raise UploadError(f"PPTX inválido o corrupto: {exc}") from exc

    slides_text: list[str] = []
    for slide in pres.slides:
        lines: list[str] = []
        for shape in slide.shapes:
            # Text frames (text boxes, placeholders)
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text:
                        lines.append(text)
            # Tables
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        lines.append(" | ".join(cells))
        slides_text.append("\n".join(lines))
    return slides_text, len(slides_text)


def _extract_text_xlsx(content: bytes) -> tuple[list[str], int]:
    """XLSX/XLSM → lista de strings, una por hoja. Cada hoja se serializa como
    grilla CSV-like (celdas separadas por `|`, filas por newline)."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:
        raise UploadError(f"Excel inválido o corrupto: {exc}") from exc

    sheets_text: list[str] = []
    try:
        for sheet in wb.worksheets:
            lines: list[str] = [f"# Hoja: {sheet.title}"]
            for row in sheet.iter_rows(values_only=True):
                # Filtrar filas completamente vacías
                if all(v is None or (isinstance(v, str) and not v.strip()) for v in row):
                    continue
                cells = [str(v) if v is not None else "" for v in row]
                lines.append(" | ".join(cells))
            sheets_text.append("\n".join(lines))
        return sheets_text, len(sheets_text)
    finally:
        wb.close()


def _extract_text_xml(content: bytes) -> tuple[list[str], int]:
    """XML → un string con el árbol formateado (etiquetas + texto).

    Para facturas SUNAT (UBL) y similares, esto da al LLM toda la estructura
    + valores. No es tan limpio como un parser específico pero es genérico.

    Tolerancia a edge cases comunes:
      - BOM al inicio (UTF-8 con BOM, UTF-16)
      - encodings declarados raros (latin-1, ISO-8859-1, Windows-1252)
      - XML mal-formados con CDATA, namespaces complicados
      - Archivos sin XML declaration
    """
    # Detectar y limpiar BOM
    if content.startswith(b"\xef\xbb\xbf"):
        content = content[3:]  # UTF-8 BOM
    elif content.startswith(b"\xff\xfe") or content.startswith(b"\xfe\xff"):
        # UTF-16 BOM (LE/BE)
        try:
            text_decoded = content.decode("utf-16")
        except UnicodeDecodeError:
            text_decoded = content.decode("utf-8", errors="replace")
    else:
        text_decoded = None

    if text_decoded is None:
        # Probar varios encodings comunes en orden
        for enc in ("utf-8", "latin-1", "cp1252", "iso-8859-1"):
            try:
                text_decoded = content.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            # Fallback final con replace
            text_decoded = content.decode("utf-8", errors="replace")

    # Limpiar BOM textual si quedó del decode
    if text_decoded.startswith("﻿"):
        text_decoded = text_decoded[1:]

    try:
        root = ET.fromstring(text_decoded)
    except ET.ParseError as exc:
        # Fallback: si el parser estricto falla, devolvemos el texto crudo
        # (sin árbol) — al menos el LLM tiene algo que leer.
        logger.warning("XML parse falló, devolviendo texto crudo: %s", exc)
        if len(text_decoded) > 50_000:
            text_decoded = text_decoded[:50_000] + "\n\n[... truncado a 50KB]"
        return [text_decoded], 1

    lines: list[str] = []

    def _walk(elem: ET.Element, depth: int = 0) -> None:
        # Tag sin namespace para que sea legible
        tag = elem.tag
        if "}" in tag:
            tag = tag.split("}", 1)[1]
        indent = "  " * depth
        attrs = " ".join(f'{k}="{v}"' for k, v in elem.attrib.items())
        attr_str = f" [{attrs}]" if attrs else ""
        text_inline = (elem.text or "").strip()
        if text_inline:
            lines.append(f"{indent}{tag}{attr_str}: {text_inline}")
        else:
            lines.append(f"{indent}{tag}{attr_str}")
        for child in elem:
            _walk(child, depth + 1)

    _walk(root)
    return ["\n".join(lines)], 1


# ────────────── Extracción de IMÁGENES EMBEBIDAS (DOCX/PPTX/XLSX) ──────────────
# Devuelven `list[tuple[page_idx, blob_bytes]]` para poder asociar la imagen al
# slide/hoja/párrafo correspondiente. Para DOCX no hay paginación nativa: todas
# se reportan en `page_idx=0`.


def extract_embedded_images_docx(content: bytes) -> list[tuple[int, bytes]]:
    """Devuelve las imágenes embebidas en un DOCX (logos, screenshots, fotos)."""
    from docx import Document

    doc = Document(BytesIO(content))
    out: list[tuple[int, bytes]] = []
    for rel in doc.part.rels.values():
        if "image" in (rel.reltype or "").lower():
            try:
                out.append((0, rel.target_part.blob))
            except Exception as exc:  # noqa: BLE001
                logger.warning("docx: falla leyendo image rel: %s", exc)
    return out


def extract_embedded_images_pptx(content: bytes) -> list[tuple[int, bytes]]:
    """Devuelve (slide_idx, blob) por cada imagen embebida en el PPTX."""
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    pres = Presentation(BytesIO(content))
    out: list[tuple[int, bytes]] = []
    for slide_idx, slide in enumerate(pres.slides):
        for shape in slide.shapes:
            try:
                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    out.append((slide_idx, shape.image.blob))
            except Exception as exc:  # noqa: BLE001
                logger.warning("pptx: falla leyendo picture: %s", exc)
                continue
    return out


def extract_embedded_images_xlsx(content: bytes) -> list[tuple[int, bytes]]:
    """Devuelve (sheet_idx, blob) por cada imagen embebida en el XLSX.

    Usa `worksheet._images` de openpyxl (API privada pero estable hace años).
    NO usa read_only mode porque ese omite las imágenes."""
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(content), data_only=True)
    out: list[tuple[int, bytes]] = []
    try:
        for sheet_idx, sheet in enumerate(wb.worksheets):
            for img in getattr(sheet, "_images", []) or []:
                try:
                    data = img._data() if callable(getattr(img, "_data", None)) else None
                    if data:
                        out.append((sheet_idx, data))
                except Exception as exc:  # noqa: BLE001
                    logger.warning("xlsx: falla leyendo imagen: %s", exc)
                    continue
        return out
    finally:
        wb.close()


def _extract_text_image(content: bytes) -> tuple[list[str], int]:
    """Imágenes: no extraemos texto en el upload — el análisis real ocurre
    cuando el LLM llama a la tool, que pasa los bytes a GPT-4o Vision. Guardamos
    un placeholder informativo en `pages_text`."""
    _ = content  # se persiste en disco; el LLM lo lee vía la tool
    return (
        ["[Imagen — el contenido se analiza con GPT-4o Vision al leer este archivo.]"],
        1,
    )


_EXTRACTORS = {
    "pdf": _extract_text_pdf,
    "docx": _extract_text_docx,
    "pptx": _extract_text_pptx,
    "xlsx": _extract_text_xlsx,
    "xml": _extract_text_xml,
    "image": _extract_text_image,
}


def _extract_text_with_metadata(
    content: bytes, original_name: str, file_type: FileType
) -> UploadMetadata:
    """Extrae el texto del archivo según su tipo y arma metadata."""
    file_id = uuid.uuid4().hex
    extractor = _EXTRACTORS.get(file_type)
    if extractor is None:
        raise UploadError(f"Tipo de archivo no soportado: {file_type}")

    pages_text, pages_count = extractor(content)
    return UploadMetadata(
        file_id=file_id,
        original_name=original_name,
        size_bytes=len(content),
        pages=pages_count,
        created_at=time.time(),
        pages_text=pages_text,
        file_type=file_type,
    )


# ============================== API pública ==============================


def detect_file_type(
    *, content_type: str | None, filename: str | None
) -> FileType | None:
    """Determina el FileType a partir del content-type del upload o, como
    fallback, la extensión del filename. Devuelve None si no se reconoce."""
    if content_type and content_type in ALLOWED_MIMES:
        return ALLOWED_MIMES[content_type]
    if filename:
        ext = Path(filename).suffix.lower().lstrip(".")
        # Algunos browsers/clientes mandan content-type vacío o genérico
        # (octet-stream); en esos casos el filename salva.
        ext_map: dict[str, FileType] = {
            "pdf": "pdf",
            "docx": "docx",
            "pptx": "pptx",
            "xlsx": "xlsx",
            "xlsm": "xlsx",
            "xls": "xlsx",
            "xml": "xml",
            # Imágenes (con vision)
            "jpg": "image",
            "jpeg": "image",
            "png": "image",
            "webp": "image",
            "heic": "image",
            "heif": "image",
            "gif": "image",
            "bmp": "image",
        }
        if ext in ext_map:
            return ext_map[ext]
    return None


def save_upload(
    content: bytes, *, original_name: str, file_type: FileType
) -> UploadMetadata:
    """Guarda un archivo en el storage temporal y devuelve su metadata.

    Soporta cualquiera de los tipos en `ALLOWED_MIMES`. La extracción de texto
    es transparente — el LLM lee `pages_text` igual sin importar el tipo.
    """
    if len(content) == 0:
        raise UploadError("Archivo vacío")
    if len(content) > MAX_BYTES:
        raise UploadError(
            f"Archivo demasiado grande: {len(content) / 1024 / 1024:.1f} MB "
            f"(máximo {MAX_BYTES / 1024 / 1024:.0f} MB)"
        )

    _cleanup_expired()

    meta = _extract_text_with_metadata(content, original_name, file_type)
    file_path = _file_path(meta.file_id, file_type)
    meta_path = _meta_path(meta.file_id)

    try:
        file_path.write_bytes(content)
        with meta_path.open("w", encoding="utf-8") as f:
            json.dump(meta.to_dict(), f, ensure_ascii=False, indent=2)
    except OSError as exc:
        file_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        raise UploadError(f"No se pudo guardar el archivo: {exc}") from exc

    logger.info(
        "Upload guardado: id=%s name=%s type=%s size=%d pages=%d",
        meta.file_id, meta.original_name, meta.file_type,
        meta.size_bytes, meta.pages,
    )
    return meta


# Compat: el nombre viejo `save_pdf(pdf_bytes, original_name)` se mantiene
# para que call sites antiguos sigan funcionando.
def save_pdf(pdf_bytes: bytes, original_name: str) -> UploadMetadata:
    """Wrapper de compat — usa `save_upload` con file_type explícito en código nuevo."""
    return save_upload(pdf_bytes, original_name=original_name, file_type="pdf")


def get_metadata(file_id: str) -> UploadMetadata | None:
    """Devuelve la metadata del archivo si existe y no expiró."""
    meta_path = _meta_path(file_id)
    if not meta_path.exists():
        return None
    try:
        with meta_path.open(encoding="utf-8") as f:
            d = json.load(f)
        meta = UploadMetadata(**d)
    except (json.JSONDecodeError, OSError, TypeError) as exc:
        logger.warning("Metadata corrupta para %s: %s", file_id, exc)
        return None
    if meta.is_expired:
        delete_upload(file_id)
        return None
    return meta


def delete_upload(file_id: str) -> bool:
    """Borra el archivo y su metadata. Devuelve True si había algo que borrar."""
    # No sabemos el file_type sin leer la meta. Borramos todos los archivos
    # que matchen `{file_id}.*` en UPLOAD_DIR.
    meta_path = _meta_path(file_id)
    existed = meta_path.exists()
    meta_path.unlink(missing_ok=True)
    for ext in _FILE_EXT.values():
        p = UPLOAD_DIR / f"{file_id}.{ext}"
        if p.exists():
            existed = True
            p.unlink(missing_ok=True)
    return existed


def get_file_bytes(file_id: str) -> tuple[bytes, FileType] | None:
    """Devuelve los bytes crudos del archivo + su tipo, si existe y no expiró."""
    meta = get_metadata(file_id)
    if meta is None:
        return None
    file_path = _file_path(file_id, meta.file_type)
    if not file_path.exists():
        return None
    return file_path.read_bytes(), meta.file_type


# Compat: nombre viejo
def get_pdf_bytes(file_id: str) -> bytes | None:
    """Wrapper de compat — devuelve solo los bytes (ignora el tipo)."""
    res = get_file_bytes(file_id)
    return res[0] if res else None

"""Storage temporal de PDFs subidos por el usuario para procesarlos con el LLM.

Flujo:
  1. Usuario sube un PDF vía POST /api/uploads/pdf (multipart).
  2. Guardamos el PDF en `UPLOAD_DIR/{file_id}.pdf` y extraemos el texto con
     PyMuPDF a `UPLOAD_DIR/{file_id}.json` (metadata + text por página).
  3. El frontend pasa `file_id` al chat WS junto con el mensaje del usuario.
  4. El LLM puede leer el texto del PDF y decidir si lo mapea a slides
     (flujo B del spec: "Quiero un contrato igual pero con la empresa y mis datos").

Cleanup:
  Cada vez que se sube un PDF, se purga cualquier archivo > TTL_SECONDS.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)

# Configuración
UPLOAD_DIR = Path("/tmp/bovapp_uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

TTL_SECONDS = 60 * 60  # 1 hora
MAX_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_MIME = "application/pdf"


class UploadError(Exception):
    """Error al procesar un upload."""


@dataclass(slots=True)
class UploadMetadata:
    """Metadata persistida junto al PDF en `{file_id}.json`."""

    file_id: str
    original_name: str
    size_bytes: int
    pages: int
    created_at: float  # unix timestamp
    # Texto por página: list[str]. Para PDFs largos esto puede ser grande,
    # pero es lo que necesita el LLM y guardarlo evita re-procesar.
    pages_text: list[str]

    @property
    def expires_at(self) -> float:
        return self.created_at + TTL_SECONDS

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    @property
    def full_text(self) -> str:
        """Texto completo concatenado, con separadores entre páginas."""
        sep = "\n\n--- Página {n} ---\n\n"
        return "".join(
            sep.format(n=i + 1) + t for i, t in enumerate(self.pages_text)
        ).strip()

    def to_dict(self, *, include_text: bool = True) -> dict[str, Any]:
        d = asdict(self)
        if not include_text:
            d.pop("pages_text", None)
        return d


# ============================== Storage ==============================


def _pdf_path(file_id: str) -> Path:
    return UPLOAD_DIR / f"{file_id}.pdf"


def _meta_path(file_id: str) -> Path:
    return UPLOAD_DIR / f"{file_id}.json"


def _cleanup_expired() -> int:
    """Borra archivos cuyo timestamp de modificación supera TTL_SECONDS.

    Llamamos esto en cada upload para no tener que correr un cron job aparte.
    Es barato (un readdir + un stat por archivo).
    """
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


def _extract_text_with_metadata(pdf_bytes: bytes, original_name: str) -> UploadMetadata:
    """Extrae texto por página del PDF + arma metadata.

    Usa PyMuPDF (`fitz`) que ya tenemos para la conversión PPTX. Es rápido y
    soporta PDFs complejos (text vectorial, layouts multi-columna).
    """
    file_id = uuid.uuid4().hex
    try:
        pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise UploadError(f"PDF inválido o corrupto: {exc}") from exc

    try:
        pages_text: list[str] = []
        for page in pdf:
            try:
                # `get_text("text")` devuelve texto plano respetando orden de lectura
                pages_text.append(page.get_text("text") or "")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Falla extrayendo texto de página: %s", exc)
                pages_text.append("")
        return UploadMetadata(
            file_id=file_id,
            original_name=original_name,
            size_bytes=len(pdf_bytes),
            pages=len(pdf),
            created_at=time.time(),
            pages_text=pages_text,
        )
    finally:
        pdf.close()


def save_pdf(pdf_bytes: bytes, original_name: str) -> UploadMetadata:
    """Guarda un PDF en el storage temporal y devuelve su metadata.

    Hace cleanup de archivos expirados antes de guardar.
    """
    if len(pdf_bytes) == 0:
        raise UploadError("Archivo vacío")
    if len(pdf_bytes) > MAX_BYTES:
        raise UploadError(
            f"Archivo demasiado grande: {len(pdf_bytes) / 1024 / 1024:.1f} MB "
            f"(máximo {MAX_BYTES / 1024 / 1024:.0f} MB)"
        )

    _cleanup_expired()

    meta = _extract_text_with_metadata(pdf_bytes, original_name)
    pdf_path = _pdf_path(meta.file_id)
    meta_path = _meta_path(meta.file_id)

    try:
        pdf_path.write_bytes(pdf_bytes)
        with meta_path.open("w", encoding="utf-8") as f:
            json.dump(meta.to_dict(), f, ensure_ascii=False, indent=2)
    except OSError as exc:
        # Si alguno falló, limpiar lo que pudo haber quedado a medias
        pdf_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        raise UploadError(f"No se pudo guardar el archivo: {exc}") from exc

    logger.info(
        "Upload guardado: id=%s name=%s size=%d pages=%d",
        meta.file_id, meta.original_name, meta.size_bytes, meta.pages,
    )
    return meta


def get_metadata(file_id: str) -> UploadMetadata | None:
    """Devuelve la metadata del archivo si existe y no expiró. None en otro caso."""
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
    """Borra el PDF y su metadata. Devuelve True si había algo que borrar."""
    pdf_path = _pdf_path(file_id)
    meta_path = _meta_path(file_id)
    existed = pdf_path.exists() or meta_path.exists()
    pdf_path.unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)
    return existed


def get_pdf_bytes(file_id: str) -> bytes | None:
    """Devuelve los bytes crudos del PDF si existe y no expiró."""
    meta = get_metadata(file_id)
    if meta is None:
        return None
    pdf_path = _pdf_path(file_id)
    if not pdf_path.exists():
        return None
    return pdf_path.read_bytes()

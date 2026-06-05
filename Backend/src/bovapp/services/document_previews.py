"""Generación on-demand de previews PDF para Office docs (Fase 10.2.3,
migrado a object_storage en Fase 16).

Para documentos que el browser no puede previsualizar nativamente (DOCX,
XLSX, PPTX, etc.) usamos LibreOffice en modo headless para convertir a PDF.
El PDF se cachea en el object storage (R2 en prod, disco local en dev) bajo
la key `document_previews/{user_id}/{document_id}.pdf`, así la segunda
apertura es inmediata.

Flujo:
  1. Frontend pide `/api/library/documents/{id}/preview.pdf`.
  2. Si el preview ya existe en el storage → lo streameamos.
  3. Si no, descargamos el documento original a /tmp, corremos
     `soffice --convert-to pdf` ahí, leemos el PDF y lo subimos al storage
     bajo la key del preview. Limpiamos los tmps.
  4. La próxima vez es cache hit directo.

Adicionalmente, el endpoint de upload dispara `ensure_preview_pdf` en
background como fire-and-forget, así los documentos nuevos ya tienen preview
listo la primera vez que se abren.
"""
from __future__ import annotations

import asyncio
import logging
import mimetypes
import shutil
import tempfile
from pathlib import Path
from uuid import UUID

from bovapp.services import object_storage

logger = logging.getLogger(__name__)

# Prefijo en el bucket para los previews cacheados (separados del documento
# original que vive bajo `documents/`).
_PREVIEW_PREFIX = "document_previews"

# Extensiones para las que LibreOffice produce un PDF útil.
PDF_CONVERTIBLE_EXTS = {
    "docx", "doc", "odt", "rtf",
    "xlsx", "xls", "xlsm", "ods", "csv",
    "pptx", "ppt", "odp",
}

# Timeout por conversión: archivos grandes pueden tardar más, pero arriba de
# 60s asumimos que se atascó (LibreOffice a veces queda colgado con docs
# corruptos).
_SOFFICE_TIMEOUT = 60.0

# Lock por document_id para evitar 2 conversiones concurrentes del mismo doc.
_locks: dict[int, asyncio.Lock] = {}


def is_convertible(extension: str) -> bool:
    """¿Esta extensión se puede convertir a PDF para preview?"""
    return extension.lower().lstrip(".") in PDF_CONVERTIBLE_EXTS


def _preview_key(document_id: int, user_id: UUID | str) -> str:
    """Key en el object storage donde vive (o vivirá) el preview cacheado."""
    return f"{_PREVIEW_PREFIX}/{user_id}/{document_id}.pdf"


async def stream_preview_pdf(document_id: int, user_id: UUID | str):
    """Stream del preview cacheado para `StreamingResponse`. Lanza
    FileNotFoundError si no existe."""
    return await object_storage.stream(_preview_key(document_id, user_id))


async def preview_exists(document_id: int, user_id: UUID | str) -> bool:
    return await object_storage.exists(_preview_key(document_id, user_id))


async def ensure_preview_pdf(
    *,
    document_id: int,
    user_id: UUID | str,
    source_rel_path: str,
    extension: str,
) -> bool:
    """Garantiza que existe el PDF preview en el storage. Lo genera si no.

    Devuelve True si al final hay un preview disponible (sea pre-existente o
    recién generado), False si:
      - La extensión no es convertible.
      - El archivo fuente no existe en el storage.
      - La conversión de soffice falla (archivo corrupto, timeout, etc.).
    """
    ext = extension.lower().lstrip(".")
    if ext not in PDF_CONVERTIBLE_EXTS:
        return False

    preview_key = _preview_key(document_id, user_id)

    # Fast-path: ya existe en el storage.
    if await object_storage.exists(preview_key):
        return True

    lock = _locks.setdefault(document_id, asyncio.Lock())
    async with lock:
        # Re-check después de tomar el lock — otra coroutine pudo haberlo hecho.
        if await object_storage.exists(preview_key):
            return True

        # Necesitamos el archivo ORIGINAL en disco local para que soffice lo lea.
        # Si el backend es R2 esto descarga a /tmp; si es local, devuelve el
        # path real sin copiar.
        from bovapp.services.documents_storage import checkout_document_file

        try:
            async with checkout_document_file(source_rel_path) as source_path:
                pdf_bytes = await _run_libreoffice_to_pdf(
                    source_path, document_id, ext
                )
        except FileNotFoundError:
            logger.warning(
                "Documento fuente no encontrado en storage: %s (doc=%s)",
                source_rel_path, document_id,
            )
            return False

        if pdf_bytes is None:
            return False

        # Subir el PDF preview al object storage para futuras lecturas.
        try:
            await object_storage.put_bytes(
                preview_key, pdf_bytes, content_type="application/pdf"
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Generé el preview pero falló el upload al storage (doc=%s): %s",
                document_id, exc,
            )
            return False

        return True


async def _run_libreoffice_to_pdf(
    source_path: Path, document_id: int, ext: str
) -> bytes | None:
    """Corre `soffice --convert-to pdf` y devuelve los bytes del PDF resultante.
    None si falla."""
    out_dir = Path(tempfile.mkdtemp(prefix="bovapp_preview_", dir="/tmp"))
    # soffice usa un perfil de usuario; si dos instancias usan el MISMO
    # perfil al mismo tiempo, una falla. Le damos a cada conversión un
    # perfil temporal único.
    profile_dir = Path(tempfile.mkdtemp(prefix="soffice_profile_", dir="/tmp"))
    profile_uri = f"file://{profile_dir}"

    # soffice genera el PDF en `outdir` con el nombre base del input,
    # cambiando solo la extensión.
    out_pdf = out_dir / f"{source_path.stem}.pdf"

    cmd = [
        "soffice",
        f"-env:UserInstallation={profile_uri}",
        "--headless",
        "--convert-to", "pdf",
        "--outdir", str(out_dir),
        str(source_path),
    ]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=_SOFFICE_TIMEOUT
            )
        except asyncio.TimeoutError:
            proc.kill()
            logger.warning(
                "soffice timeout convirtiendo doc=%s ext=%s",
                document_id, ext,
            )
            return None

        if proc.returncode != 0:
            logger.warning(
                "soffice fallo (rc=%s) convirtiendo doc=%s ext=%s: %s",
                proc.returncode, document_id, ext,
                (stderr or b"").decode(errors="ignore")[:300],
            )
            return None

        if not out_pdf.exists() or out_pdf.stat().st_size == 0:
            logger.warning(
                "soffice rc=0 pero no se generó %s (stdout=%s)",
                out_pdf,
                (stdout or b"").decode(errors="ignore")[:200],
            )
            return None

        return out_pdf.read_bytes()
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Error inesperado convirtiendo doc=%s ext=%s: %s",
            document_id, ext, exc,
        )
        return None
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
        shutil.rmtree(profile_dir, ignore_errors=True)


async def delete_preview_pdf(document_id: int, user_id: UUID | str) -> bool:
    """Borra el PDF cacheado del storage. True si se borró algo."""
    deleted = await object_storage.delete(_preview_key(document_id, user_id))
    if deleted:
        # Limpiamos también el lock huérfano
        _locks.pop(document_id, None)
    return deleted


def schedule_preview_generation(
    *,
    document_id: int,
    user_id: UUID | str,
    source_rel_path: str,
    extension: str,
) -> None:
    """Dispara la generación del preview en background (fire-and-forget).

    Pensado para el endpoint de upload: no bloqueamos la respuesta esperando
    los ~2s de soffice; cuando el usuario abra el preview ya estará listo (o,
    en el peor caso, se generará on-demand)."""
    if not is_convertible(extension):
        return

    async def _run() -> None:
        try:
            await ensure_preview_pdf(
                document_id=document_id,
                user_id=user_id,
                source_rel_path=source_rel_path,
                extension=extension,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Background preview generation falló para doc=%s: %s",
                document_id, exc,
            )

    asyncio.create_task(_run())


# Para satisfacer call sites legacy que importaban este helper. Las APIs
# nuevas reciben rel_path en vez de Path local — pero el frontend del módulo
# Documents nunca lee esto directamente.
def _mime_for_extension(ext: str) -> str:
    return mimetypes.guess_type(f"x.{ext}")[0] or "application/octet-stream"

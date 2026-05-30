"""Generación on-demand de previews PDF para Office docs (Fase 10.2.3).

Para documentos que el browser no puede previsualizar nativamente (DOCX,
XLSX, PPTX, etc.) usamos LibreOffice en modo headless para convertir a PDF.
El PDF se cachea en disco para que la segunda apertura sea instantánea.

Flujo:
  1. Frontend pide `/api/library/documents/{id}/preview.pdf`.
  2. Si ya existe en `PREVIEWS_BASE/{user_id}/{document_id}.pdf` → lo servimos.
  3. Si no, corremos `soffice --convert-to pdf` en subproceso async, con un
     perfil de usuario único (`-env:UserInstallation=...`) para que dos
     conversiones en paralelo no se peleen.
  4. Cacheamos y servimos.

Adicionalmente, el endpoint de upload dispara `ensure_preview_pdf` en
background como fire-and-forget, así los documentos nuevos ya tienen preview
listo la primera vez que se abren.
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
from pathlib import Path
from uuid import UUID

logger = logging.getLogger(__name__)

# Cache persistente, paralelo a DOCUMENTS_BASE. NO expira (lo limpiamos solo al
# borrar el documento original).
PREVIEWS_BASE = Path("/app/data/document_previews")
PREVIEWS_BASE.mkdir(parents=True, exist_ok=True)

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


def get_preview_pdf_path(document_id: int, user_id: UUID | str) -> Path:
    """Path en disco donde vive (o vivirá) el preview cacheado."""
    return PREVIEWS_BASE / str(user_id) / f"{document_id}.pdf"


async def ensure_preview_pdf(
    *,
    document_id: int,
    user_id: UUID | str,
    source_path: Path,
    extension: str,
) -> Path | None:
    """Devuelve el path al PDF cacheado; lo genera si no existe.

    Retorna None si:
      - La extensión no es convertible.
      - El archivo fuente no existe.
      - La conversión de soffice falla (archivo corrupto, timeout, etc.).
    """
    ext = extension.lower().lstrip(".")
    if ext not in PDF_CONVERTIBLE_EXTS:
        return None
    if not source_path.exists():
        return None

    out_path = get_preview_pdf_path(document_id, user_id)
    # Fast-path: ya existe.
    if out_path.exists() and out_path.stat().st_size > 0:
        return out_path

    lock = _locks.setdefault(document_id, asyncio.Lock())
    async with lock:
        # Re-check después de tomar el lock — otra coroutine pudo haberlo hecho.
        if out_path.exists() and out_path.stat().st_size > 0:
            return out_path

        out_path.parent.mkdir(parents=True, exist_ok=True)

        # soffice usa un perfil de usuario; si dos instancias usan el MISMO
        # perfil al mismo tiempo, una falla. Le damos a cada conversión un
        # perfil temporal único.
        profile_dir = Path(
            tempfile.mkdtemp(prefix="soffice_profile_", dir="/tmp")
        )
        profile_uri = f"file://{profile_dir}"

        # soffice genera el PDF en `outdir` con el nombre base del input,
        # cambiando solo la extensión. Como nuestro source es `{document_id}.{ext}`,
        # el PDF generado será `{document_id}.pdf` — coincide con out_path. ✓
        cmd = [
            "soffice",
            f"-env:UserInstallation={profile_uri}",
            "--headless",
            "--convert-to", "pdf",
            "--outdir", str(out_path.parent),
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

            if not out_path.exists() or out_path.stat().st_size == 0:
                logger.warning(
                    "soffice rc=0 pero no se generó %s (stdout=%s)",
                    out_path,
                    (stdout or b"").decode(errors="ignore")[:200],
                )
                return None

            return out_path
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Error inesperado convirtiendo doc=%s ext=%s: %s",
                document_id, ext, exc,
            )
            return None
        finally:
            shutil.rmtree(profile_dir, ignore_errors=True)


def delete_preview_pdf(document_id: int, user_id: UUID | str) -> bool:
    """Borra el PDF cacheado si existe. True si se borró algo."""
    out_path = get_preview_pdf_path(document_id, user_id)
    if out_path.exists():
        out_path.unlink(missing_ok=True)
        # Limpiamos también el lock huérfano
        _locks.pop(document_id, None)
        return True
    return False


def schedule_preview_generation(
    *,
    document_id: int,
    user_id: UUID | str,
    source_path: Path,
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
                source_path=source_path,
                extension=extension,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Background preview generation falló para doc=%s: %s",
                document_id, exc,
            )

    asyncio.create_task(_run())

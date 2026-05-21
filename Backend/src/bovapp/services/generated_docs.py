"""Storage temporal para PDFs/PPTXs generados por el agente.

Cuando el LLM llama la tool `generate_document`, generamos el archivo y lo
guardamos acá. Devolvemos un `download_id` que el frontend usa para descargar.

Es paralelo a `pdf_uploads.py` (que guarda los archivos que SUBE el usuario);
acá guardamos los archivos que GENERA el agente. Separados porque tienen
flujos de vida distintos.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

GENERATED_DIR = Path("/tmp/bovapp_generated")
GENERATED_DIR.mkdir(parents=True, exist_ok=True)

# TTL más largo que uploads: el usuario puede demorar en abrir/descargar.
TTL_SECONDS = 24 * 60 * 60  # 24 horas


@dataclass(slots=True)
class GeneratedDoc:
    download_id: str
    filename: str  # nombre con el que se le sirve al cliente
    format: str  # "pdf" | "pptx"
    size_bytes: int
    created_at: float

    @property
    def expires_at(self) -> float:
        return self.created_at + TTL_SECONDS

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at


def _path_for(download_id: str, ext: str) -> Path:
    return GENERATED_DIR / f"{download_id}.{ext}"


def _meta_path(download_id: str) -> Path:
    return GENERATED_DIR / f"{download_id}.meta"


def _cleanup_expired() -> None:
    """Borra archivos > TTL en background del próximo save."""
    cutoff = time.time() - TTL_SECONDS
    try:
        for entry in GENERATED_DIR.iterdir():
            try:
                if entry.stat().st_mtime < cutoff:
                    entry.unlink(missing_ok=True)
            except OSError:
                continue
    except OSError as exc:
        logger.warning("Cleanup falló: %s", exc)


def save_generated(content: bytes, filename: str, format: str) -> GeneratedDoc:
    """Guarda los bytes generados y devuelve metadata con el download_id."""
    _cleanup_expired()
    download_id = uuid.uuid4().hex
    ext = format.lower()
    path = _path_for(download_id, ext)
    path.write_bytes(content)

    meta = GeneratedDoc(
        download_id=download_id,
        filename=filename,
        format=ext,
        size_bytes=len(content),
        created_at=time.time(),
    )
    # Guardamos meta como simple texto (no JSON para evitar overhead)
    _meta_path(download_id).write_text(
        f"{meta.filename}\n{meta.format}\n{meta.size_bytes}\n{meta.created_at}\n",
        encoding="utf-8",
    )
    logger.info(
        "Generated doc saved: id=%s name=%s size=%d format=%s",
        download_id, filename, len(content), ext,
    )
    return meta


def get_generated(download_id: str) -> tuple[bytes, GeneratedDoc] | None:
    """Devuelve (bytes, metadata) si existe y no expiró."""
    meta_path = _meta_path(download_id)
    if not meta_path.exists():
        return None
    try:
        lines = meta_path.read_text(encoding="utf-8").strip().split("\n")
        if len(lines) < 4:
            return None
        meta = GeneratedDoc(
            download_id=download_id,
            filename=lines[0],
            format=lines[1],
            size_bytes=int(lines[2]),
            created_at=float(lines[3]),
        )
    except (OSError, ValueError):
        return None
    if meta.is_expired:
        _meta_path(download_id).unlink(missing_ok=True)
        _path_for(download_id, meta.format).unlink(missing_ok=True)
        return None
    path = _path_for(download_id, meta.format)
    if not path.exists():
        return None
    return path.read_bytes(), meta

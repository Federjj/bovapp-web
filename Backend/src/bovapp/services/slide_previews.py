"""Storage temporal para previews de slides generados por el modo Slides del chat.

Cuando el usuario está en modo Slides y le pide al asistente que arme una
presentación, el LLM llama la tool `generate_slide_preview` con la lista de
slides. La tool renderiza cada slide a HTML (1280×720) y guarda el conjunto
acá con un `preview_id`. El frontend después:
  - Pide los HTMLs individuales para mostrar el carrusel inline.
  - Cuando el usuario aprieta "Descargar PDF" o "Descargar PPTX", llama un
    endpoint que toma esta preview ya armada y la convierte al formato final.

Esto es paralelo a `generated_docs.py` (que guarda PDFs/PPTXs ya listos) y a
`pdf_uploads.py` (PDFs que sube el usuario). TTL más corto (1h) porque el
preview es efímero — si el usuario quiere conservar algo, descarga el PDF/PPTX.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PREVIEW_DIR = Path("/tmp/bovapp_slide_previews")
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

# TTL del CACHE en disco. Pasado este tiempo el archivo se borra del temp, pero
# el preview NO desaparece — se reconstruye on-the-fly desde Message.tool_calls
# en BD (ver api/slide_previews.py → _rebuild_from_db). 24h da margen amplio
# para sesiones activas; los más viejos se regeneran al pedirlos.
TTL_SECONDS = 24 * 60 * 60  # 24 horas


@dataclass(slots=True)
class SlidePreviewItem:
    """Un slide individual dentro de un preview."""

    index: int
    template: str
    data: dict[str, Any]
    # HTML ya renderizado con assets embebidos (data:URLs) para que el iframe
    # del frontend pueda mostrarlo sin más network calls.
    html: str


@dataclass(slots=True)
class SlidePreview:
    preview_id: str
    user_id: str
    slides: list[SlidePreviewItem] = field(default_factory=list)
    base_name: str = "presentacion"
    created_at: float = 0.0

    @property
    def expires_at(self) -> float:
        return self.created_at + TTL_SECONDS

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    @property
    def slides_count(self) -> int:
        return len(self.slides)


def _path_for(preview_id: str) -> Path:
    return PREVIEW_DIR / f"{preview_id}.json"


def _cleanup_expired() -> None:
    cutoff = time.time() - TTL_SECONDS
    try:
        for entry in PREVIEW_DIR.iterdir():
            try:
                if entry.stat().st_mtime < cutoff:
                    entry.unlink(missing_ok=True)
            except OSError:
                continue
    except OSError as exc:
        logger.warning("Cleanup falló: %s", exc)


def save_preview(
    *,
    user_id: str,
    slides: list[SlidePreviewItem],
    base_name: str = "presentacion",
) -> SlidePreview:
    """Persiste el preview a disco como JSON y devuelve el meta."""
    _cleanup_expired()
    preview_id = uuid.uuid4().hex
    preview = SlidePreview(
        preview_id=preview_id,
        user_id=user_id,
        slides=slides,
        base_name=base_name,
        created_at=time.time(),
    )
    serialized = {
        "preview_id": preview.preview_id,
        "user_id": preview.user_id,
        "base_name": preview.base_name,
        "created_at": preview.created_at,
        "slides": [asdict(s) for s in slides],
    }
    _path_for(preview_id).write_text(
        json.dumps(serialized, ensure_ascii=False), encoding="utf-8"
    )
    logger.info(
        "Slide preview saved: id=%s user=%s slides=%d",
        preview_id, user_id, len(slides),
    )
    return preview


def rebuild_preview(
    *,
    preview_id: str,
    user_id: str,
    slides: list[SlidePreviewItem],
    base_name: str = "presentacion",
) -> SlidePreview:
    """Como `save_preview` pero CONSERVA el `preview_id` existente (en lugar de
    crear uno nuevo). Se usa cuando reconstruimos un preview que expiró del
    cache desde los datos persistidos en BD (Message.tool_calls).
    """
    _cleanup_expired()
    preview = SlidePreview(
        preview_id=preview_id,
        user_id=user_id,
        slides=slides,
        base_name=base_name,
        created_at=time.time(),
    )
    serialized = {
        "preview_id": preview.preview_id,
        "user_id": preview.user_id,
        "base_name": preview.base_name,
        "created_at": preview.created_at,
        "slides": [asdict(s) for s in slides],
    }
    _path_for(preview_id).write_text(
        json.dumps(serialized, ensure_ascii=False), encoding="utf-8"
    )
    logger.info(
        "Slide preview REBUILT from BD: id=%s user=%s slides=%d",
        preview_id, user_id, len(slides),
    )
    return preview


def get_preview(preview_id: str) -> SlidePreview | None:
    """Devuelve el preview si existe, pertenece al user esperado (filtrado
    arriba en el endpoint) y no expiró."""
    path = _path_for(preview_id)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        slides = [
            SlidePreviewItem(
                index=int(s["index"]),
                template=str(s["template"]),
                data=dict(s.get("data") or {}),
                html=str(s["html"]),
            )
            for s in raw.get("slides", [])
        ]
        preview = SlidePreview(
            preview_id=str(raw["preview_id"]),
            user_id=str(raw["user_id"]),
            slides=slides,
            base_name=str(raw.get("base_name") or "presentacion"),
            created_at=float(raw.get("created_at") or 0.0),
        )
    except (KeyError, ValueError, TypeError):
        return None
    if preview.is_expired:
        path.unlink(missing_ok=True)
        return None
    return preview

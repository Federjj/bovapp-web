"""Endpoint POST /api/documents/generate — recibe spec de slides, devuelve PDF/PPTX."""
from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from bovapp.models import User
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.documents import (
    DocumentRenderError,
    generate_document,
    load_manifest,
    make_filename,
)
from bovapp.services.generated_docs import get_generated

logger = logging.getLogger(__name__)

router = APIRouter()


class SlideSpec(BaseModel):
    """Una slide a renderizar."""

    template: str = Field(
        ...,
        description="ID del template (relativo a templates/slides/, sin extensión). Ej: 'flota/01_portada'.",
    )
    data: dict[str, Any] = Field(
        default_factory=dict,
        description="Variables Jinja2 que la template necesita. Ver manifest.json para el schema.",
    )


class GenerateDocumentRequest(BaseModel):
    slides: list[SlideSpec] = Field(..., min_length=1, max_length=50)
    format: Literal["pdf", "pptx"] = "pdf"
    pptx_mode: Literal["editable", "visual"] = Field(
        default="editable",
        description=(
            "Solo aplica si format='pptx'. "
            "'editable' (default): texto editable via LibreOffice, diseño ~80%. "
            "'visual': imagen full-bleed por slide, diseño 100% pero no editable."
        ),
    )
    base_name: str | None = Field(
        default=None,
        description="Nombre base del archivo (sin extensión). Si None, usa 'reporte'.",
    )


@router.post("/generate", dependencies=[Depends(require_csrf)])
async def generate(
    payload: GenerateDocumentRequest,
    _: Annotated[User, Depends(get_current_user)],
) -> Response:
    """Renderiza la lista de slides al formato pedido y la devuelve como descarga.

    Requiere sesión válida. El documento se sirve inline (sin guardarlo en el
    storage temporal — para eso usá el tool `generate_document` del LLM que
    sí devuelve `download_id`).
    """
    try:
        data, content_type = await generate_document(
            [s.model_dump() for s in payload.slides],
            format=payload.format,
            pptx_mode=payload.pptx_mode,
        )
    except DocumentRenderError as exc:
        # Errores de template o data malformada → 422 (problema del cliente)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except Exception as exc:
        logger.exception("Generate document failed")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, f"Falla interna: {exc}"
        ) from exc

    filename = make_filename(payload.format, payload.base_name)
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-cache",
        },
    )


@router.get("/manifest")
async def get_manifest(
    _: Annotated[User, Depends(get_current_user)],
) -> dict[str, Any]:
    """Devuelve el manifest.json con el catálogo de templates disponibles.

    Lo lee el frontend (para UI) o el LLM (para saber qué templates puede invocar).
    """
    return load_manifest()


@router.get("/{download_id}/download")
async def download_generated(
    download_id: str,
    _: Annotated[User, Depends(get_current_user)],
) -> Response:
    """Descarga un documento generado por el agente (PDF o PPTX) por download_id.

    El LLM genera documentos vía la tool `generate_document`. Esa tool guarda
    el archivo en storage temporal y devuelve un download_id que el frontend
    usa con este endpoint para que el usuario lo baje.

    TTL del archivo: 24 horas. Después devuelve 404.
    """
    result = get_generated(download_id)
    if result is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Documento no encontrado o expirado (TTL 24h)",
        )
    data, meta = result
    media_type = (
        "application/pdf"
        if meta.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{meta.filename}"',
            "Cache-Control": "private, max-age=300",
        },
    )

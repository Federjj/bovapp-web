"""Endpoints REST para el modo Slides del chat.

Flujo:
  1. Usuario manda pedido de reporte → agent llama tool `generate_slide_preview`.
  2. La tool renderiza cada slide a HTML y guarda en disco temporal con un
     `preview_id`. También guarda los `args` (slides[{template, data}]) en
     `Message.tool_calls` (JSON) → BD persistente.
  3. Frontend recibe el tool_call con `preview_id` y muestra carrusel.
  4. Frontend hace GET /api/slide-previews/{id} → metadata + array de slides.
  5. Frontend hace GET /api/slide-previews/{id}/slides/{n} → HTML del slide N
     (se inyecta en un <iframe srcDoc>).
  6. Click en "Descargar PDF/PPTX" → POST /api/slide-previews/{id}/export →
     genera el documento final y devuelve `{download_id}`.

Persistencia:
  El cache en disco tiene TTL 24h. Después de eso, cuando alguien pida el
  preview lo RECONSTRUIMOS on-the-fly desde `Message.tool_calls` en BD
  (re-renderizamos cada slide HTML desde su `template` + `data` originales).
  Esto significa que el preview NUNCA expira mientras la conversación exista
  en BD — solo hay un pequeño costo de latencia al primer acceso post-cache-miss.

Seguridad: el preview tiene `user_id` y el endpoint valida que coincida con
`current_user.id`. Otro user no puede leer ni exportar el preview de alguien más.
"""
from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.api.http_utils import content_disposition
from bovapp.db import get_db
from bovapp.models import Conversation, Message, MessageRole, User
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.documents import (
    DocumentRenderError,
    generate_document,
    load_logo_data_url,
    make_filename,
    render_slide_html,
)
from bovapp.services.generated_docs import save_generated
from bovapp.services.slide_previews import (
    SlidePreview,
    SlidePreviewItem,
    get_preview,
    rebuild_preview,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class SlidePreviewItemOut(BaseModel):
    index: int
    template: str
    # NO devolvemos `html` acá (puede ser pesado, ~50-200KB por slide); el
    # front lo pide individualmente por slide vía /slides/{n}.


class SlidePreviewOut(BaseModel):
    preview_id: str
    slides_count: int
    base_name: str
    expires_at: float
    slides: list[SlidePreviewItemOut]


class ExportPreviewRequest(BaseModel):
    format: Literal["pdf", "pptx"] = "pdf"
    pptx_mode: Literal["editable", "visual"] = "editable"


class ExportPreviewResponse(BaseModel):
    download_id: str
    format: str
    filename: str
    size_bytes: int


async def _find_preview_spec_in_db(
    preview_id: str, user: User, db: AsyncSession
) -> tuple[list[dict[str, Any]], str] | None:
    """Busca en BD un Message del usuario que tenga un tool_call de
    `generate_slide_preview` cuyo resultado contenga el `preview_id` pedido.
    Devuelve (slides_spec, base_name) o None si no se encuentra.

    Recorre los messages del user en orden inverso (más recientes primero) y
    revisa el JSON de `tool_calls`. Como los previews suelen pedirse en chats
    recientes, esta búsqueda termina rápido en la práctica.
    """
    stmt = (
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.user_id == user.id)
        .where(Message.role == MessageRole.ASSISTANT)
        .where(Message.tool_calls.isnot(None))
        .order_by(Message.id.desc())
        .limit(500)  # busqueda razonable; previews vivos no son tan viejos
    )
    rows = (await db.execute(stmt)).scalars().all()
    for msg in rows:
        for tc in msg.tool_calls or []:
            if tc.get("name") != "generate_slide_preview":
                continue
            result = tc.get("result") or {}
            if not result.get("ok"):
                continue
            if result.get("preview_id") != preview_id:
                continue
            # ¡Encontrado! Los args tienen los slides originales.
            args = tc.get("args") or {}
            slides = args.get("slides") or []
            base_name = args.get("base_name") or result.get("base_name") or "presentacion"
            if isinstance(slides, list) and slides:
                return slides, str(base_name)
            return None
    return None


async def _load_logo_for_user(user: User, db: AsyncSession) -> str | None:
    """Lee el BusinessProfile del user y devuelve el data URL de su logo (o None)."""
    from bovapp.models import BusinessProfile

    bp = (
        await db.execute(
            select(BusinessProfile).where(BusinessProfile.user_id == user.id)
        )
    ).scalar_one_or_none()
    return await load_logo_data_url(bp)


def _rerender_preview(
    preview_id: str,
    user: User,
    slides_spec: list[dict[str, Any]],
    base_name: str,
    logo_data_url: str | None = None,
) -> SlidePreview:
    """Re-renderiza los HTMLs de un preview a partir del spec original guardado
    en BD y lo persiste de nuevo en disco temporal (manteniendo el mismo
    `preview_id` así los frontends viejos siguen funcionando)."""
    rendered: list[SlidePreviewItem] = []
    for i, slide in enumerate(slides_spec):
        if not isinstance(slide, dict):
            continue
        template_id = slide.get("template")
        data = slide.get("data") or {}
        if not template_id or not isinstance(template_id, str):
            continue
        if not isinstance(data, dict):
            data = {}
        try:
            html = render_slide_html(
                template_id, data, embed_assets=True, logo_data_url=logo_data_url
            )
        except DocumentRenderError as exc:
            logger.warning(
                "No se pudo re-renderizar slide #%d (%s) del preview %s: %s",
                i, template_id, preview_id, exc,
            )
            # Slide HTML mínimo de error para no romper el carrusel
            html = (
                f"<!DOCTYPE html><html><body style='font-family:sans-serif;padding:40px'>"
                f"<h2>No se pudo renderizar este slide</h2>"
                f"<p>Template: {template_id}</p>"
                f"<p>Error: {exc}</p>"
                f"</body></html>"
            )
        rendered.append(
            SlidePreviewItem(index=i, template=template_id, data=data, html=html)
        )
    return rebuild_preview(
        preview_id=preview_id,
        user_id=str(user.id),
        slides=rendered,
        base_name=base_name,
    )


async def load_preview_for_user(
    preview_id: str, user: User, db: AsyncSession
) -> SlidePreview | None:
    """Carga el preview de un usuario DADO (cache o reconstrucción desde BD).

    Devuelve None si no existe ni en cache ni en los mensajes de ESE usuario —
    el caller decide si eso es un 404 (endpoint autenticado) o un link roto
    (visor público). El `user` acá es siempre el DUEÑO del preview: para el
    visor público lo cargamos desde `SharedLink.user_id`, no desde la sesión.
    """
    preview = get_preview(preview_id)
    if preview is not None and preview.user_id == str(user.id):
        return preview
    # Fallback: buscar en BD por preview_id en tool_calls del user
    found = await _find_preview_spec_in_db(preview_id, user, db)
    if found is None:
        return None
    slides_spec, base_name = found
    logger.info(
        "Reconstruyendo preview %s desde BD (cache miss): %d slides",
        preview_id, len(slides_spec),
    )
    # Aplicamos el logo actual del user al reconstruir. Si el user actualizó
    # su logo entre el preview original y el cache miss, el nuevo se aplica.
    logo_data_url = await _load_logo_for_user(user, db)
    return _rerender_preview(
        preview_id, user, slides_spec, base_name, logo_data_url=logo_data_url
    )


async def _require_owned_preview(
    preview_id: str, user: User, db: AsyncSession
) -> SlidePreview:
    """Igual que `load_preview_for_user` pero lanza 404 si no se encuentra.
    Usado por los endpoints autenticados (el `user` es el de la sesión)."""
    preview = await load_preview_for_user(preview_id, user, db)
    if preview is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Preview no encontrado. Pídele a Sia que regenere el reporte.",
        )
    return preview


@router.get("/{preview_id}", response_model=SlidePreviewOut)
async def get_preview_metadata(
    preview_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> SlidePreviewOut:
    """Devuelve metadata del preview + lista de slides (sin el HTML).

    Si el preview expiró del cache en disco, lo reconstruye desde BD.
    """
    preview = await _require_owned_preview(preview_id, user, db)
    return SlidePreviewOut(
        preview_id=preview.preview_id,
        slides_count=preview.slides_count,
        base_name=preview.base_name,
        expires_at=preview.expires_at,
        slides=[
            SlidePreviewItemOut(index=s.index, template=s.template)
            for s in preview.slides
        ],
    )


@router.get("/{preview_id}/slides/{index}", response_class=None)
async def get_preview_slide_html(
    preview_id: str,
    index: int,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """Devuelve el HTML completo del slide N (text/html). El frontend lo
    inyecta en un <iframe srcDoc> para mostrar el preview real.
    """
    from fastapi.responses import HTMLResponse

    preview = await _require_owned_preview(preview_id, user, db)
    matches = [s for s in preview.slides if s.index == index]
    if not matches:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Slide #{index} no existe en este preview"
        )
    return HTMLResponse(
        content=matches[0].html,
        headers={
            "Cache-Control": "private, max-age=60",
            "X-Frame-Options": "SAMEORIGIN",
        },
    )


@router.get("/{preview_id}/download/{format}")
async def download_preview_direct(
    preview_id: str,
    format: Literal["pdf", "pptx"],
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """Descarga directa de PDF/PPTX del preview — regenera siempre.

    Sirve directamente como respuesta HTTP. Como el preview se reconstruye
    desde `Message.tool_calls` cuando expira el cache, este endpoint funciona
    para CUALQUIER preview que tenga el message original en BD — sin TTL.

    Es la URL que el frontend usa en su menú de descarga (en lugar del
    POST /export + GET /api/documents/{id}/download que generaba un
    download_id temporal de 24h).
    """
    from fastapi.responses import StreamingResponse

    preview = await _require_owned_preview(preview_id, user, db)
    slides_spec = [
        {"template": s.template, "data": s.data} for s in preview.slides
    ]
    logo_data_url = await _load_logo_for_user(user, db)

    try:
        data, _ = await generate_document(
            slides_spec,
            format=format,
            pptx_mode="editable",
            logo_data_url=logo_data_url,
        )
    except DocumentRenderError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"No se pudo generar: {exc}",
        ) from exc
    except Exception as exc:
        logger.exception("Download preview falló")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, f"Falla interna: {exc}"
        ) from exc

    filename = make_filename(format, preview.base_name)
    media_type = (
        "application/pdf"
        if format == "pdf"
        else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    import io
    return StreamingResponse(
        io.BytesIO(data),
        media_type=media_type,
        headers={
            "Content-Disposition": content_disposition(filename),
            "Cache-Control": "private, max-age=60",
        },
    )


@router.post(
    "/{preview_id}/export",
    response_model=ExportPreviewResponse,
    dependencies=[Depends(require_csrf)],
)
async def export_preview(
    preview_id: str,
    payload: ExportPreviewRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ExportPreviewResponse:
    """Exporta el preview a PDF o PPTX. Lo guarda en el storage de
    generated_docs y devuelve un download_id que el frontend usa con
    GET /api/documents/{id}/download.

    Si el preview expiró del cache, se reconstruye desde BD primero.
    """
    preview = await _require_owned_preview(preview_id, user, db)

    # Reconstruimos el formato `[{template, data}]` que `generate_document`
    # espera, a partir del preview guardado.
    slides_spec = [
        {"template": s.template, "data": s.data} for s in preview.slides
    ]

    # Cargar el logo del user (puede haberse actualizado desde el preview)
    logo_data_url = await _load_logo_for_user(user, db)

    try:
        data, _ = await generate_document(
            slides_spec,
            format=payload.format,
            pptx_mode=payload.pptx_mode,
            logo_data_url=logo_data_url,
        )
    except DocumentRenderError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"No se pudo generar: {exc}",
        ) from exc
    except Exception as exc:
        logger.exception("Export preview falló")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, f"Falla interna: {exc}"
        ) from exc

    filename = make_filename(payload.format, preview.base_name)
    meta = save_generated(data, filename=filename, format=payload.format)
    return ExportPreviewResponse(
        download_id=meta.download_id,
        format=meta.format,
        filename=meta.filename,
        size_bytes=meta.size_bytes,
    )

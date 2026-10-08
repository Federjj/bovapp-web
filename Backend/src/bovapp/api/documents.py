"""Endpoint POST /api/documents/generate — recibe spec de slides, devuelve PDF/PPTX."""
from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.api.http_utils import content_disposition
from bovapp.db import get_db
from bovapp.models import Conversation, Message, MessageRole, User
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.documents import (
    DocumentRenderError,
    generate_document,
    load_manifest,
    make_filename,
)
from bovapp.services.generated_docs import get_generated, save_generated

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
    storage temporal — para eso usa el tool `generate_document` del LLM que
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
            "Content-Disposition": content_disposition(filename),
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
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Descarga un documento generado (DOCX/PDF/PPTX) por download_id.

    Estrategia de 2 niveles:
      1. **Cache caliente** (`generated_docs`, TTL 24h): si el archivo está
         en disco, lo servimos directo. Instantáneo.
      2. **Fallback regenerar desde BD**: si expiró del cache, buscamos en
         `Message.tool_calls` un tool_call (`generate_business_document` o
         `generate_slide_preview`) cuyos `result.downloads[*].download_id`
         contenga este `download_id`. Si lo encontramos, extraemos los args
         originales y RE-GENERAMOS el documento on-the-fly.

    Esto significa que los documentos NO expiran mientras el chat siga
    existiendo en BD — solo hay un pequeño costo de latencia (~2-5s) la
    primera vez que se pide después del cache miss.
    """
    # 1) Cache caliente
    result = get_generated(download_id)
    if result is not None:
        data, meta = result
        return _serve_doc(data, meta.filename, meta.format)

    # 2) Fallback: buscar en BD el tool_call que produjo este download_id
    rebuilt = await _rebuild_from_tool_call(download_id, user, db)
    if rebuilt is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Documento no encontrado. Si lo viste en un chat más viejo, "
            "puede que el mensaje fue borrado o el formato cambió.",
        )
    data, filename, fmt = rebuilt
    # Cachear el resultado regenerado para próximas descargas (mismo download_id)
    try:
        save_generated(data, filename=filename, format=fmt)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo cachear el doc regenerado: %s", exc)
    return _serve_doc(data, filename, fmt)


_MIME_BY_FORMAT = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def _serve_doc(data: bytes, filename: str, fmt: str) -> Response:
    return Response(
        content=data,
        media_type=_MIME_BY_FORMAT.get(fmt, "application/octet-stream"),
        headers={
            "Content-Disposition": content_disposition(filename),
            "Cache-Control": "private, max-age=300",
        },
    )


async def _rebuild_from_tool_call(
    download_id: str, user: User, db: AsyncSession
) -> tuple[bytes, str, str] | None:
    """Busca en BD un tool_call que produjo este download_id y regenera el doc.

    Soporta:
      - `generate_business_document`: regenera DOCX/PDF desde content_markdown.
      - `generar_preliminar_factura`: vuelve a dibujar el PDF desde el historial
        de preliminares (`result.preliminar_id`).
      - `generate_slide_preview` (exports): regenera desde slides[].
        NOTE: en la práctica los exports de slides van por POST a
        /slide-previews/{id}/export que generan un download_id NUEVO cada vez,
        así que el primer download_id no queda en ningún tool_call. Pero si
        el frontend re-genera y guarda el id por ahí, el fallback igual aplica
        para business_documents (el caso del user).

    Returns (bytes, filename, format) o None si no se encuentra.
    """
    stmt = (
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.user_id == user.id)
        .where(Message.role == MessageRole.ASSISTANT)
        .where(Message.tool_calls.isnot(None))
        .order_by(Message.id.desc())
        .limit(500)
    )
    rows = (await db.execute(stmt)).scalars().all()

    for msg in rows:
        for tc in msg.tool_calls or []:
            nombre = tc.get("name")
            if nombre not in ("generate_business_document", "generar_preliminar_factura"):
                continue
            result = tc.get("result") or {}
            if not result.get("ok"):
                continue
            downloads = result.get("downloads") or []
            matching = next(
                (d for d in downloads if d.get("download_id") == download_id),
                None,
            )
            if matching is None:
                continue

            if nombre == "generar_preliminar_factura":
                # La preliminar se vuelve a dibujar desde su historial (no desde los
                # args: el calendario pudo cambiar y el PDF debe ser el mismo).
                return await _regenerate_preliminar(result, user, db, matching.get("filename"))

            # ¡Encontrado! Regeneramos desde los args originales del tool_call
            args = tc.get("args") or {}
            wanted_format = matching.get("format") or "docx"
            return await _regenerate_business_doc(
                args, wanted_format, user, db, matching.get("filename"),
            )
    return None


async def _regenerate_preliminar(
    result: dict[str, Any],
    user: User,
    db: AsyncSession,
    original_filename: str | None = None,
) -> tuple[bytes, str, str] | None:
    """Vuelve a dibujar el PDF de una preliminar desde `preliminares_factura`."""
    from bovapp.services.preliminares_bovapp import (
        ErrorPreliminar,
        nombre_archivo,
        obtener_preliminar,
        pdf_de_registro,
    )

    try:
        reg = await obtener_preliminar(db, user.id, int(result.get("preliminar_id")))
    except (ErrorPreliminar, TypeError, ValueError):
        return None
    try:
        pdf = await pdf_de_registro(reg)
    except ErrorPreliminar as exc:
        # La preliminar guardada ya no se puede dibujar: se responde 404, como
        # cuando falla regenerar un business_document.
        logger.warning("No se pudo volver a dibujar la preliminar %s: %s", reg.id, exc)
        return None
    return pdf, original_filename or nombre_archivo(reg), "pdf"


async def _regenerate_business_doc(
    args: dict[str, Any],
    wanted_format: str,
    user: User,
    db: AsyncSession,
    original_filename: str | None = None,
) -> tuple[bytes, str, str] | None:
    """Llama el generador de business_document con los args persistidos."""
    from bovapp.models import BusinessProfile
    from bovapp.services.business_docs import (
        BusinessDocError,
        generate_business_document,
        make_business_doc_filename,
    )

    content_md = str(args.get("content_markdown") or "").strip()
    if not content_md:
        return None
    base_name = str(args.get("base_name") or "documento")

    bp = (
        await db.execute(
            select(BusinessProfile).where(BusinessProfile.user_id == user.id)
        )
    ).scalar_one_or_none()

    try:
        gen = await generate_business_document(
            content_markdown=content_md,
            business_profile=bp,
            formats=[wanted_format],  # type: ignore[list-item]
        )
    except BusinessDocError as exc:
        logger.warning("Falló regenerar business_doc: %s", exc)
        return None

    if wanted_format == "docx" and gen.docx_bytes is not None:
        filename = original_filename or make_business_doc_filename("docx", base_name)
        return gen.docx_bytes, filename, "docx"
    if wanted_format == "pdf" and gen.pdf_bytes is not None:
        filename = original_filename or make_business_doc_filename("pdf", base_name)
        return gen.pdf_bytes, filename, "pdf"
    return None

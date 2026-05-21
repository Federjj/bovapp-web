"""Endpoints para subir y leer PDFs temporales que el LLM puede procesar."""
from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel

from bovapp.models import User
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.pdf_uploads import (
    ALLOWED_MIME,
    MAX_BYTES,
    UploadError,
    delete_upload,
    get_metadata,
    get_pdf_bytes,
    save_pdf,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class UploadInfoResponse(BaseModel):
    """Lo que devolvemos al frontend tras subir o consultar un archivo.

    `pages_text` no se incluye por default (puede ser grande); para obtener el
    texto extraído usar `/api/uploads/{id}/text`.
    """

    file_id: str
    original_name: str
    size_bytes: int
    pages: int
    created_at: float
    expires_at: float


def _meta_to_response(meta) -> UploadInfoResponse:  # type: ignore[no-untyped-def]
    return UploadInfoResponse(
        file_id=meta.file_id,
        original_name=meta.original_name,
        size_bytes=meta.size_bytes,
        pages=meta.pages,
        created_at=meta.created_at,
        expires_at=meta.expires_at,
    )


@router.post(
    "/pdf",
    response_model=UploadInfoResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_pdf(
    _: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
) -> UploadInfoResponse:
    """Recibe un PDF, lo guarda temporalmente y extrae texto.

    El cliente usa el `file_id` devuelto en sus próximos mensajes al chat WS
    para que el LLM pueda leer el contenido.
    """
    if file.content_type and file.content_type != ALLOWED_MIME:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Solo se aceptan PDFs (recibido: {file.content_type})",
        )

    # Leemos en memoria. Para 10 MB es OK; si alguna vez subimos el límite
    # mucho más alto, habría que hacer streaming a disco.
    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo demasiado grande (máximo {MAX_BYTES // (1024 * 1024)} MB)",
        )

    try:
        meta = save_pdf(content, original_name=file.filename or "documento.pdf")
    except UploadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    return _meta_to_response(meta)


@router.get("/{file_id}", response_model=UploadInfoResponse)
async def get_upload_info(
    file_id: str,
    _: Annotated[User, Depends(get_current_user)],
) -> UploadInfoResponse:
    """Devuelve metadata del archivo (sin el texto extraído)."""
    meta = get_metadata(file_id)
    if meta is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Archivo no encontrado o expirado (TTL 1h)",
        )
    return _meta_to_response(meta)


@router.get("/{file_id}/text")
async def get_upload_text(
    file_id: str,
    _: Annotated[User, Depends(get_current_user)],
    page: int | None = None,
) -> dict[str, object]:
    """Devuelve el texto extraído del PDF.

    Sin `page`: devuelve todo el texto + lista de páginas.
    Con `page=N` (1-indexed): solo esa página.
    """
    meta = get_metadata(file_id)
    if meta is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Archivo no encontrado o expirado (TTL 1h)",
        )

    if page is not None:
        if page < 1 or page > meta.pages:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Página fuera de rango (1..{meta.pages})",
            )
        return {
            "file_id": meta.file_id,
            "page": page,
            "text": meta.pages_text[page - 1],
        }

    return {
        "file_id": meta.file_id,
        "pages": meta.pages,
        "full_text": meta.full_text,
        "pages_text": meta.pages_text,
    }


@router.get("/{file_id}/file")
async def download_upload(
    file_id: str,
    _: Annotated[User, Depends(get_current_user)],
) -> Response:
    """Devuelve los bytes crudos del PDF (útil para descarga / preview)."""
    meta = get_metadata(file_id)
    if meta is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Archivo no encontrado o expirado (TTL 1h)",
        )
    data = get_pdf_bytes(file_id)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{meta.original_name}"',
            "Cache-Control": "private, max-age=300",
        },
    )


@router.delete(
    "/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_upload_endpoint(
    file_id: str,
    _: Annotated[User, Depends(get_current_user)],
) -> Response:
    """Borra explícitamente el archivo (no espera al cleanup automático)."""
    delete_upload(file_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

"""Endpoints para subir y leer archivos temporales (PDF/DOCX/PPTX/XLSX/XML)
que el LLM puede procesar."""
from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel

from bovapp.api.http_utils import content_disposition
from bovapp.models import User
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.pdf_uploads import (
    MAX_BYTES,
    SUPPORTED_LABEL,
    UploadError,
    delete_upload,
    detect_file_type,
    get_file_bytes,
    get_metadata,
    save_upload,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class UploadInfoResponse(BaseModel):
    """Lo que devolvemos al frontend tras subir o consultar un archivo.

    `pages_text` no se incluye por default (puede ser grande); para obtener el
    texto extraído usar `/api/uploads/{id}/text`.

    `file_type` describe el tipo detectado: pdf, docx, pptx, xlsx, xml.
    El frontend lo usa para mostrar el icono correcto.
    """

    file_id: str
    original_name: str
    size_bytes: int
    pages: int
    created_at: float
    expires_at: float
    file_type: str = "pdf"


def _meta_to_response(meta) -> UploadInfoResponse:  # type: ignore[no-untyped-def]
    return UploadInfoResponse(
        file_id=meta.file_id,
        original_name=meta.original_name,
        size_bytes=meta.size_bytes,
        pages=meta.pages,
        created_at=meta.created_at,
        expires_at=meta.expires_at,
        file_type=meta.file_type,
    )


# Mantenemos `/pdf` como el endpoint principal (compat con frontend actual)
# pero ahora acepta TODOS los tipos soportados (PDF, DOCX, PPTX, XLSX, XML).
# El nombre del path es histórico; lo dejamos así para no romper clients viejos.
@router.post(
    "/pdf",
    response_model=UploadInfoResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_file(
    _: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
) -> UploadInfoResponse:
    """Recibe un archivo (PDF/DOCX/PPTX/XLSX/XML), lo guarda temporalmente y
    extrae texto para que el LLM lo pueda procesar.

    El cliente usa el `file_id` devuelto en sus próximos mensajes al chat WS
    para que el LLM lea el contenido vía la tool `analyze_uploaded_pdf`.

    Nota: el path se llama `/pdf` por compat histórica con el frontend, pero
    el endpoint acepta múltiples formatos.
    """
    file_type = detect_file_type(
        content_type=file.content_type, filename=file.filename
    )
    if file_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Tipo de archivo no soportado: {file.content_type or '(sin tipo)'}. "
            f"Se aceptan: {SUPPORTED_LABEL}.",
        )

    # Leemos en memoria (max 10 MB es OK)
    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo demasiado grande (máximo {MAX_BYTES // (1024 * 1024)} MB)",
        )

    try:
        meta = save_upload(
            content,
            original_name=file.filename or f"documento.{file_type}",
            file_type=file_type,
        )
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
    """Devuelve los bytes crudos del archivo (útil para preview/descarga)."""
    meta = get_metadata(file_id)
    if meta is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Archivo no encontrado o expirado (TTL 1h)",
        )
    result = get_file_bytes(file_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")
    data, file_type = result
    # Mime type según el tipo (para que el browser muestre/baje correctamente)
    mime_by_type = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xml": "application/xml",
        # Para imágenes derivamos el MIME real del filename original.
        "image": "image/jpeg",
    }
    media = mime_by_type.get(file_type, "application/octet-stream")
    if file_type == "image":
        ext = (meta.original_name.rsplit(".", 1)[-1] or "").lower()
        media = {
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "png": "image/png",
            "webp": "image/webp",
            "heic": "image/heic",
            "heif": "image/heif",
            "gif": "image/gif",
            "bmp": "image/bmp",
        }.get(ext, "image/jpeg")
    return Response(
        content=data,
        media_type=media,
        headers={
            "Content-Disposition": content_disposition(
                meta.original_name, inline=True
            ),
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

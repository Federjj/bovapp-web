"""Endpoints REST del módulo "Biblioteca de Documentos" (Fase 10.1).

Expone dos sub-recursos bajo `/api/library/`:
  - `/folders`     — carpetas anidadas (árbol self-referencial)
  - `/documents`   — archivos del usuario con metadata (nombre, descripción,
                     buses asociados, fecha de vencimiento, etc.)

Nota sobre el path: usamos `/api/library/...` en vez de `/api/documents/...`
para no chocar con el router viejo `bovapp.api.documents` que sirve descargas
de los documentos GENERADOS por Sia (manifest, /generate, /{id}/download)."""
from __future__ import annotations

import hashlib
import logging
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, delete as sa_delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.api.http_utils import content_disposition
from bovapp.db import get_db
from bovapp.models import (
    Bus,
    Document,
    DocumentBus,
    DocumentScope,
    Expense,
    ExtraIncome,
    Folder,
    Invoice,
    User,
)
from bovapp.schemas.document import (
    DocumentBusShare,
    DocumentMoveResult,
    DocumentRead,
    DocumentUpdate,
    FolderCreate,
    FolderRead,
    FolderUpdate,
    InvoiceToDocumentRequest,
    LocateResult,
)
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.document_expiry_extractor import schedule_expiry_extraction
from bovapp.services.document_previews import (
    delete_preview_pdf,
    ensure_preview_pdf,
    is_convertible,
    schedule_preview_generation,
)
from bovapp.services.documents_storage import (
    DOCUMENT_MAX_BYTES,
    delete_document_file,
    extract_text_from_document,
    normalize_extension,
    save_document_file,
    stream_document,
)
from bovapp.services.invoices import delete_invoice_file, read_invoice_bytes
from bovapp.services.reclassify import (
    DOCUMENT_NAME_MAX,
    document_name_from_invoice,
    invoice_display_name,
)
from bovapp.services.timezone import today_lima

logger = logging.getLogger(__name__)

router = APIRouter()


# ════════════════════════════════════════════════════════════════════════════
#                              FOLDERS
# ════════════════════════════════════════════════════════════════════════════


@router.get("/folders", response_model=list[FolderRead])
async def list_folders(
    current_user: Annotated[User, Depends(get_current_user)],
    parent_folder_id: int | None = Query(
        None, description="Si se pasa, devuelve solo los hijos directos"
    ),
    db: AsyncSession = Depends(get_db),
) -> list[Folder]:
    """Lista carpetas del usuario. Si `parent_folder_id` se omite, devuelve
    TODAS (el frontend arma el árbol). Si se pasa, devuelve solo los hijos
    directos de ese nodo (o las raíces si pasas 0/null)."""
    stmt = select(Folder).where(Folder.user_id == current_user.id)
    if parent_folder_id is not None:
        stmt = stmt.where(Folder.parent_folder_id == parent_folder_id)
    stmt = stmt.order_by(Folder.name)
    return list((await db.execute(stmt)).scalars().all())


async def _find_folder_by_name(
    *,
    user_id,
    parent_folder_id: int | None,
    name: str,
    db: AsyncSession,
    exclude_id: int | None = None,
) -> Folder | None:
    """Busca una carpeta con `name` exacto bajo `parent_folder_id`. Si
    `exclude_id` se pasa, lo excluye (útil para rename: comparar contra OTRAS
    carpetas, no contra sí misma)."""
    conditions = [
        Folder.user_id == user_id,
        Folder.name == name,
    ]
    if parent_folder_id is None:
        conditions.append(Folder.parent_folder_id.is_(None))
    else:
        conditions.append(Folder.parent_folder_id == parent_folder_id)
    if exclude_id is not None:
        conditions.append(Folder.id != exclude_id)
    return (
        await db.execute(select(Folder).where(*conditions).limit(1))
    ).scalar_one_or_none()


async def _find_available_folder_name(
    *,
    user_id,
    parent_folder_id: int | None,
    base_name: str,
    db: AsyncSession,
    exclude_id: int | None = None,
    max_iter: int = 200,
) -> str:
    """Auto-rename estilo Windows/Drive: si `base_name` está libre lo devuelve;
    si no, prueba `base (1)`, `base (2)`, ... hasta encontrar uno disponible.
    Si `base_name` ya termina en `(N)`, empieza desde `N+1` para evitar saltos
    extraños."""
    import re
    match = re.match(r"^(.*) \((\d+)\)$", base_name)
    if match:
        root = match.group(1)
        start = int(match.group(2)) + 1
    else:
        root = base_name
        start = 1

    if not match:
        existing = await _find_folder_by_name(
            user_id=user_id,
            parent_folder_id=parent_folder_id,
            name=root,
            db=db,
            exclude_id=exclude_id,
        )
        if existing is None:
            return root

    for i in range(start, start + max_iter):
        candidate = f"{root} ({i})"
        existing = await _find_folder_by_name(
            user_id=user_id,
            parent_folder_id=parent_folder_id,
            name=candidate,
            db=db,
            exclude_id=exclude_id,
        )
        if existing is None:
            return candidate
    import time
    return f"{root} ({int(time.time())})"


@router.post(
    "/folders",
    response_model=FolderRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_folder(
    payload: FolderCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Folder:
    """Crea una carpeta. `parent_folder_id` null = carpeta raíz.

    Auto-rename silencioso si el nombre choca con otra carpeta del mismo
    parent: queda como "X", "X (1)", "X (2)"... (estilo Windows/Drive). Sin
    409 — el frontend no necesita manejar conflicto."""
    if payload.parent_folder_id is not None:
        parent = await db.get(Folder, payload.parent_folder_id)
        if parent is None or parent.user_id != current_user.id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Carpeta padre no encontrada"
            )

    # Auto-rename silencioso
    final_name = await _find_available_folder_name(
        user_id=current_user.id,
        parent_folder_id=payload.parent_folder_id,
        base_name=payload.name.strip(),
        db=db,
    )

    folder = Folder(
        user_id=current_user.id,
        name=final_name,
        parent_folder_id=payload.parent_folder_id,
    )
    db.add(folder)
    await db.commit()
    await db.refresh(folder)
    return folder


@router.patch(
    "/folders/{folder_id}",
    response_model=FolderRead,
    dependencies=[Depends(require_csrf)],
)
async def update_folder(
    folder_id: int,
    payload: FolderUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Folder:
    """Renombra y/o mueve una carpeta. Para mover a raíz: `parent_folder_id=null`
    explícito. Anti-ciclo: no puedes mover una carpeta dentro de sí misma o de
    sus descendientes."""
    folder = await db.get(Folder, folder_id)
    if folder is None or folder.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Carpeta no encontrada")

    data = payload.model_dump(exclude_unset=True)

    # Movemos primero (si aplica) porque el parent final determina dónde
    # buscamos colisiones de nombre.
    if "parent_folder_id" in data:
        new_parent = data["parent_folder_id"]
        if new_parent is not None:
            if new_parent == folder.id:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    "Una carpeta no puede ser su propio padre.",
                )
            parent = await db.get(Folder, new_parent)
            if parent is None or parent.user_id != current_user.id:
                raise HTTPException(
                    status.HTTP_404_NOT_FOUND, "Carpeta padre no encontrada"
                )
            # Walk up: si alguno de los ancestros del nuevo parent es esta
            # carpeta, sería un ciclo. Bound: max 100 niveles por seguridad.
            cur = parent
            for _ in range(100):
                if cur.id == folder.id:
                    raise HTTPException(
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                        "No puedes mover una carpeta dentro de su propio subárbol.",
                    )
                if cur.parent_folder_id is None:
                    break
                cur = await db.get(Folder, cur.parent_folder_id)
                if cur is None:
                    break
        folder.parent_folder_id = new_parent

    # Auto-rename silencioso: si el nuevo nombre (o el nombre actual tras
    # mover a otra carpeta) choca con otra carpeta del mismo parent, lo
    # ajustamos a "X (1)", "X (2)"... Excluímos a la propia carpeta del check.
    desired_name = (data.get("name") or folder.name).strip()
    final_name = await _find_available_folder_name(
        user_id=current_user.id,
        parent_folder_id=folder.parent_folder_id,
        base_name=desired_name,
        db=db,
        exclude_id=folder.id,
    )
    folder.name = final_name

    try:
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "No se pudo guardar el cambio en la carpeta.",
        ) from exc
    await db.refresh(folder)
    return folder


@router.get("/folders/{folder_id}/summary")
async def get_folder_summary(
    folder_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Resumen de qué hay dentro de una carpeta (recursivamente).

    Pensado para el diálogo de confirmación antes de borrar: el frontend
    necesita saber "esta carpeta tiene N documentos y M subcarpetas" para
    advertir al usuario antes de la acción destructiva.
    """
    folder = await db.get(Folder, folder_id)
    if folder is None or folder.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Carpeta no encontrada")

    # Subcarpetas DIRECTAS (hijas inmediatas)
    direct_subfolders = (
        await db.execute(
            select(func.count(Folder.id)).where(Folder.parent_folder_id == folder_id)
        )
    ).scalar_one()

    # Documentos DIRECTOS (en esta carpeta solamente)
    direct_documents = (
        await db.execute(
            select(func.count(Document.id)).where(Document.folder_id == folder_id)
        )
    ).scalar_one()

    # Subcarpetas TOTALES (todo el subárbol)
    descendant_folder_ids = await _collect_descendant_folder_ids(folder_id, db)
    total_subfolders = len(descendant_folder_ids)

    # Documentos TOTALES (todo el subárbol, incluyendo esta carpeta y descendientes)
    all_folder_ids = descendant_folder_ids | {folder_id}
    total_documents = (
        await db.execute(
            select(func.count(Document.id)).where(
                Document.folder_id.in_(all_folder_ids)
            )
        )
    ).scalar_one()

    return {
        "folder_id": folder_id,
        "name": folder.name,
        "direct_subfolders": direct_subfolders,
        "direct_documents": direct_documents,
        "total_subfolders": total_subfolders,
        "total_documents": total_documents,
    }


@router.delete(
    "/folders/{folder_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_folder(
    folder_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    cascade: bool = Query(
        False,
        description="Si true, borra también todos los subdocumentos y subcarpetas",
    ),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Borra una carpeta. Por defecto SOLO borra si está vacía. Si `cascade=true`
    borra todo el subárbol + los archivos de los documentos contenidos."""
    folder = await db.get(Folder, folder_id)
    if folder is None or folder.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Carpeta no encontrada")

    if not cascade:
        # Refusal si tiene contenido.
        n_subfolders = (
            await db.execute(
                select(Folder.id).where(Folder.parent_folder_id == folder_id).limit(1)
            )
        ).first()
        n_docs = (
            await db.execute(
                select(Document.id).where(Document.folder_id == folder_id).limit(1)
            )
        ).first()
        if n_subfolders is not None or n_docs is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "La carpeta no está vacía. Usa `cascade=true` para borrar el contenido.",
            )
    else:
        # Cascade manual:
        #   1. Recolectar IDs de todas las carpetas descendientes (incluyendo
        #      la raíz que estamos borrando).
        #   2. Listar los documentos contenidos en todas esas carpetas.
        #   3. Borrar de disco los archivos físicos + previews cacheados.
        #   4. Borrar BULK las filas de Document.
        #      ⚠️ ESTO ES CRÍTICO: el FK Document.folder_id es ON DELETE SET
        #      NULL, no CASCADE. Si solo borramos el Folder, los documentos
        #      quedarían huérfanos en raíz (folder_id=null) en lugar de
        #      eliminarse — bug histórico de Fase 10.1.
        #   5. Borrar el Folder raíz. Las subcarpetas se van solas vía el
        #      ON DELETE CASCADE de Folder.parent_folder_id.
        descendant_ids = await _collect_descendant_folder_ids(folder_id, db)
        descendant_ids.add(folder_id)
        if descendant_ids:
            docs = (
                await db.execute(
                    select(Document).where(Document.folder_id.in_(descendant_ids))
                )
            ).scalars().all()
            for d in docs:
                if d.file_path:
                    try:
                        await delete_document_file(d.file_path)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning(
                            "Falló borrar archivo de documento %s: %s", d.id, exc
                        )
                # Cleanup del preview PDF cacheado (si existe).
                try:
                    await delete_preview_pdf(d.id, d.user_id)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Falló borrar preview PDF de documento %s: %s", d.id, exc
                    )
            # Bulk delete de las filas de Document. Hacemos esto ANTES del
            # delete del Folder para que el SET NULL del FK no convierta
            # los folder_id en null (los queremos borrados, no huérfanos).
            if docs:
                await db.execute(
                    sa_delete(Document).where(
                        Document.folder_id.in_(descendant_ids)
                    )
                )

    await db.delete(folder)
    await db.commit()


async def _collect_descendant_folder_ids(
    root_id: int, db: AsyncSession
) -> set[int]:
    """BFS para obtener IDs de TODAS las carpetas descendientes (no incluye
    el root). Bound: max profundidad razonable para no loopear si la BD
    quedara en estado raro."""
    out: set[int] = set()
    frontier = {root_id}
    for _ in range(50):  # max profundidad 50 (suficiente)
        if not frontier:
            break
        rows = (
            await db.execute(
                select(Folder.id).where(Folder.parent_folder_id.in_(frontier))
            )
        ).scalars().all()
        new_ids = set(rows) - out
        if not new_ids:
            break
        out.update(new_ids)
        frontier = new_ids
    return out


# ════════════════════════════════════════════════════════════════════════════
#                              DOCUMENTS
# ════════════════════════════════════════════════════════════════════════════


async def _document_to_read(
    db: AsyncSession, current_user: User, doc: Document
) -> DocumentRead:
    """Serializa un Document → DocumentRead poblando `buses`."""
    buses_out: list[DocumentBusShare] = []
    alias_map: dict[int, str] = {}
    if doc.scope == DocumentScope.UN_BUS and doc.bus_id is not None:
        bus = await db.get(Bus, doc.bus_id)
        if bus:
            buses_out.append(DocumentBusShare(bus_id=bus.id, alias=bus.alias))
    elif doc.bus_links:
        # Cargamos los aliases de una.
        alias_map = {
            b.id: b.alias
            for b in (
                await db.execute(select(Bus).where(Bus.user_id == current_user.id))
            )
            .scalars()
            .all()
        }
        buses_out = [
            DocumentBusShare(bus_id=link.bus_id, alias=alias_map.get(link.bus_id))
            for link in doc.bus_links
        ]
    return DocumentRead(
        id=doc.id,
        name=doc.name,
        description=doc.description,
        fecha_subida=doc.fecha_subida,
        fecha_vencimiento=doc.fecha_vencimiento,
        folder_id=doc.folder_id,
        file_mime=doc.file_mime,
        file_extension=doc.file_extension,
        file_size_bytes=doc.file_size_bytes,
        original_filename=doc.original_filename,
        scope=doc.scope,
        bus_id=doc.bus_id,
        buses=buses_out,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _parse_csv_ints(raw: str | None) -> list[int] | None:
    if not raw or not raw.strip():
        return None
    try:
        return [int(x.strip()) for x in raw.split(",") if x.strip()]
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Debe ser CSV de enteros (ej. '1,2,3')",
        ) from exc


@router.get("/documents", response_model=list[DocumentRead])
async def list_documents(
    current_user: Annotated[User, Depends(get_current_user)],
    folder_id: int | None = Query(None, description="Filtrar por carpeta"),
    in_root: bool | None = Query(
        None,
        description="Si true, devuelve documentos en la raíz (folder_id IS NULL)",
    ),
    q: str | None = Query(None, description="Busca en name + description"),
    extension: str | None = Query(None, description="Ej. 'pdf' o 'jpg'"),
    bus_ids: str | None = Query(None, description="CSV de bus_ids"),
    scope: DocumentScope | None = Query(None),
    vence_antes: date | None = Query(
        None, description="fecha_vencimiento <= esta fecha"
    ),
    vence_despues: date | None = Query(
        None, description="fecha_vencimiento >= esta fecha"
    ),
    vencidos: bool | None = Query(
        None, description="true=solo vencidos (vencimiento < hoy)"
    ),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentRead]:
    """Lista documentos con filtros combinables. Sin filtros = todos los del user."""
    parsed_bus_ids = _parse_csv_ints(bus_ids)

    stmt = (
        select(Document)
        .where(Document.user_id == current_user.id)
        .options(selectinload(Document.bus_links))
        .order_by(Document.fecha_subida.desc(), Document.id.desc())
    )
    if folder_id is not None:
        stmt = stmt.where(Document.folder_id == folder_id)
    elif in_root is True:
        stmt = stmt.where(Document.folder_id.is_(None))

    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Document.name.ilike(like), Document.description.ilike(like))
        )
    if extension:
        stmt = stmt.where(Document.file_extension == extension.lstrip(".").lower())
    if scope is not None:
        stmt = stmt.where(Document.scope == scope)
    if vence_antes is not None:
        stmt = stmt.where(Document.fecha_vencimiento <= vence_antes)
    if vence_despues is not None:
        stmt = stmt.where(Document.fecha_vencimiento >= vence_despues)
    if vencidos is True:
        stmt = stmt.where(Document.fecha_vencimiento < today_lima())

    if parsed_bus_ids is not None:
        # Docs que tocan esos buses: UN_BUS directo, o asociado vía
        # document_buses, O scope=TODOS_LOS_BUSES.
        shared_sub = select(DocumentBus.document_id).where(
            DocumentBus.bus_id.in_(parsed_bus_ids)
        )
        stmt = stmt.where(
            or_(
                Document.bus_id.in_(parsed_bus_ids),
                Document.id.in_(shared_sub),
                Document.scope == DocumentScope.TODOS_LOS_BUSES,
            )
        )

    docs = list((await db.execute(stmt)).scalars().all())
    out: list[DocumentRead] = []
    for d in docs:
        out.append(await _document_to_read(db, current_user, d))
    return out


@router.get("/documents/{document_id}", response_model=DocumentRead)
async def get_document(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DocumentRead:
    doc = (
        await db.execute(
            select(Document)
            .where(Document.id == document_id)
            .options(selectinload(Document.bus_links))
        )
    ).scalar_one_or_none()
    if doc is None or doc.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado")
    return await _document_to_read(db, current_user, doc)


@router.get("/documents/{document_id}/file")
async def get_document_file(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Sirve el archivo original con `Content-Disposition: inline` para que el
    browser lo MUESTRE (PDF en iframe, imagen en <img>) en vez de descargarlo.

    Streamea desde el object storage (R2 en prod, disco local en dev).
    """
    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado")
    if not doc.file_path:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Archivo no encontrado"
        )
    try:
        chunks = await stream_document(doc.file_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Archivo no encontrado"
        ) from exc
    return StreamingResponse(
        chunks,
        media_type=doc.file_mime or "application/octet-stream",
        headers={
            "Content-Disposition": content_disposition(
                doc.original_filename, inline=True
            ),
            "Cache-Control": "private, max-age=300",
        },
    )


@router.get("/documents/{document_id}/text")
async def get_document_text(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Devuelve el texto extraído del documento al subirlo.

    Pensado para previews de XML/TXT que el browser no puede previsualizar
    nativamente. Para DOCX/XLSX/PPTX preferimos `/preview.pdf` (LibreOffice).
    El texto ya se extrae en el POST de upload (Fase 10.1) — solo lo devolvemos
    cacheado. Para imágenes devuelve null (Sia hará Vision on-demand en
    Fase 10.3)."""
    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado")
    return {
        "text": doc.extracted_text,
        "extension": doc.file_extension,
    }


@router.get("/documents/{document_id}/preview.pdf")
async def get_document_preview_pdf(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Devuelve un PDF generado con LibreOffice para preview de Office docs.

    Soporta: DOCX, DOC, XLSX, XLS, CSV, PPTX, PPT, ODT, ODS, ODP, RTF.

    El PDF se cachea en el object storage (R2 en prod, disco local en dev)
    bajo la key `document_previews/{user_id}/{id}.pdf`, así la segunda
    apertura es instantánea. La primera apertura toma ~2-3s.

    Devuelve 415 si la extensión no es convertible, 502 si la conversión falla
    (archivo corrupto, timeout, etc.). En esos casos el frontend cae al
    preview de texto extraído."""
    from bovapp.services.document_previews import stream_preview_pdf

    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado")

    if not is_convertible(doc.file_extension):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"No generamos preview para .{doc.file_extension}",
        )

    if not doc.file_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")

    ok = await ensure_preview_pdf(
        document_id=doc.id,
        user_id=doc.user_id,
        source_rel_path=doc.file_path,
        extension=doc.file_extension,
    )
    if not ok:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "No se pudo generar el preview (archivo corrupto o no compatible)",
        )

    try:
        chunks = await stream_preview_pdf(doc.id, doc.user_id)
    except FileNotFoundError as exc:
        # Race condition extrema: el preview existía al chequear pero ya no.
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Preview no disponible"
        ) from exc

    return StreamingResponse(
        chunks,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="preview.pdf"',
            "Cache-Control": "private, max-age=600",
        },
    )


async def _find_document_by_name(
    *,
    user_id,
    folder_id: int | None,
    name: str,
    db: AsyncSession,
) -> Document | None:
    """Busca un documento con `name` exacto en `folder_id` del usuario."""
    return (
        await db.execute(
            select(Document)
            .where(
                Document.user_id == user_id,
                Document.folder_id.is_(None) if folder_id is None else Document.folder_id == folder_id,
                Document.name == name,
            )
            .limit(1)
        )
    ).scalar_one_or_none()


async def _find_available_name(
    *,
    user_id,
    folder_id: int | None,
    base_name: str,
    db: AsyncSession,
    max_iter: int = 200,
) -> str:
    """Devuelve el primer nombre disponible:
    `base`, `base (1)`, `base (2)`...

    Si `base_name` ya termina en `(N)` (ej. "SOAT (1)"), tomamos la raíz y
    seguimos desde N+1, así no quedan saltos raros."""
    # Detectar sufijo " (N)" en base_name
    import re
    match = re.match(r"^(.*) \((\d+)\)$", base_name)
    if match:
        root = match.group(1)
        start = int(match.group(2)) + 1
    else:
        root = base_name
        start = 1

    # Primera prueba: el nombre tal cual (sin sufijo). Solo si no había sufijo.
    if not match:
        existing = await _find_document_by_name(
            user_id=user_id, folder_id=folder_id, name=root, db=db
        )
        if existing is None:
            return root

    for i in range(start, start + max_iter):
        candidate = f"{root} ({i})"
        existing = await _find_document_by_name(
            user_id=user_id, folder_id=folder_id, name=candidate, db=db
        )
        if existing is None:
            return candidate
    # Fallback ultra improbable: si después de 200 iteraciones no encontramos
    # uno libre, devolvemos con timestamp para no fallar el upload.
    import time
    return f"{root} ({int(time.time())})"


@router.post(
    "/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_document(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=200),
    description: str | None = Form(None),
    folder_id: int | None = Form(None),
    fecha_vencimiento: date | None = Form(None),
    scope: DocumentScope = Form(DocumentScope.GENERAL),
    bus_id: int | None = Form(None),
    # CSV de bus_ids para scope=VARIOS_BUSES (ej. "1,2,3").
    bus_ids: str | None = Form(None),
    # Qué hacer si ya existe un documento con el mismo `name` en `folder_id`:
    #   None         → devolver 409 con info del existente y `suggested_name`.
    #   "auto_rename"→ guardar con un nombre nuevo: "X", "X (1)", "X (2)"...
    #   "replace"    → reemplazar el documento existente in-place (mismo id).
    on_conflict: str | None = Query(None, pattern="^(auto_rename|replace)$"),
    db: AsyncSession = Depends(get_db),
) -> DocumentRead:
    """Sube un documento + crea el registro con su metadata.

    El cuerpo es multipart/form-data porque mezclamos archivo + metadata.
    Extrae texto al subir para los formatos textuales (PDF/DOCX/PPTX/XLSX/XML)
    y lo cachea en `extracted_text` para que Sia lo pueda leer rápido.

    Detección de nombres duplicados (estilo Windows/Drive): si ya existe un
    documento con el mismo `name` en la misma carpeta, devolvemos 409 con el
    documento existente y un `suggested_name` ("X (1)") — el frontend muestra
    un diálogo para que el usuario elija reemplazar, mantener ambos o cancelar.
    """
    # Validar carpeta (si la pasaron)
    if folder_id is not None:
        folder = await db.get(Folder, folder_id)
        if folder is None or folder.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Carpeta no encontrada")

    content = await file.read()
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Archivo vacío")
    if len(content) > DOCUMENT_MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo demasiado grande (máximo {DOCUMENT_MAX_BYTES // (1024*1024)} MB)",
        )

    filename = file.filename or "documento"
    mime = file.content_type or "application/octet-stream"
    ext = normalize_extension(filename, mime)

    parsed_bus_ids = _parse_csv_ints(bus_ids) or []
    bus_links_to_add = await _resolve_bus_associations(
        current_user, scope, bus_id, parsed_bus_ids, db
    )

    sha = hashlib.sha256(content).hexdigest()
    extracted_text = extract_text_from_document(content, extension=ext)

    final_name = name.strip()

    # ── Detección de conflicto por nombre ──
    existing = await _find_document_by_name(
        user_id=current_user.id, folder_id=folder_id, name=final_name, db=db
    )

    if existing is not None:
        if on_conflict is None:
            # Sin estrategia → 409. El frontend decide.
            suggested = await _find_available_name(
                user_id=current_user.id,
                folder_id=folder_id,
                base_name=final_name,
                db=db,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "name_conflict",
                    "message": f'Ya existe un documento llamado "{final_name}" en esta carpeta',
                    "existing_id": existing.id,
                    "existing_name": existing.name,
                    "existing_original_filename": existing.original_filename,
                    "existing_fecha_subida": existing.fecha_subida.isoformat(),
                    "suggested_name": suggested,
                },
            )

        if on_conflict == "auto_rename":
            # Buscamos un nombre disponible y seguimos como upload nuevo.
            final_name = await _find_available_name(
                user_id=current_user.id,
                folder_id=folder_id,
                base_name=final_name,
                db=db,
            )
            # Fallthrough al flujo normal de creación.

        elif on_conflict == "replace":
            # Reemplazamos in-place: borramos el archivo viejo + preview cacheado,
            # actualizamos los campos, guardamos el archivo nuevo. Mantenemos
            # el mismo `id` para preservar referencias (Sia, links en chat, etc.).
            if existing.file_path:
                try:
                    await delete_document_file(existing.file_path)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "No pude borrar archivo viejo al reemplazar doc %s: %s",
                        existing.id, exc,
                    )
            try:
                await delete_preview_pdf(existing.id, existing.user_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "No pude borrar preview viejo al reemplazar doc %s: %s",
                    existing.id, exc,
                )

            # Limpiar bus_links viejos (los regeneramos según lo que mandó el form)
            await db.execute(
                DocumentBus.__table__.delete().where(
                    DocumentBus.document_id == existing.id
                )
            )

            # Actualizar campos
            existing.description = description
            existing.fecha_vencimiento = fecha_vencimiento
            existing.file_mime = mime[:80]
            existing.file_extension = ext
            existing.file_size_bytes = len(content)
            existing.original_filename = filename[:255]
            existing.file_sha256 = sha
            existing.extracted_text = extracted_text
            existing.scope = scope
            existing.bus_id = bus_id if scope == DocumentScope.UN_BUS else None

            # Guardar archivo nuevo (mismo id, posiblemente distinto ext)
            rel_path = await save_document_file(
                user_id=str(current_user.id),
                document_id=existing.id,
                content=content,
                extension=ext,
            )
            existing.file_path = rel_path

            # Regenerar bus_links
            for bid in bus_links_to_add:
                db.add(DocumentBus(document_id=existing.id, bus_id=bid))

            await db.commit()
            doc = (
                await db.execute(
                    select(Document)
                    .where(Document.id == existing.id)
                    .options(selectinload(Document.bus_links))
                )
            ).scalar_one()

            # Pre-generar el preview nuevo en background
            schedule_preview_generation(
                document_id=doc.id,
                user_id=doc.user_id,
                source_rel_path=doc.file_path,
                extension=doc.file_extension,
            )
            # Archivo nuevo (típicamente un SOAT/RT renovado) sin vencimiento
            # puesto a mano → leerlo del archivo NUEVO, igual que una subida
            # normal. Antes el reemplazo dejaba el documento sin fecha y sin
            # aviso hasta que (con suerte) pasara el scheduler de 6 h.
            if doc.fecha_vencimiento is None and (
                doc.extracted_text or doc.file_extension == "pdf"
            ):
                schedule_expiry_extraction(doc.id)
            return await _document_to_read(db, current_user, doc)

    # ── Flujo normal de creación (no había conflicto, o auto_rename ya resolvió) ──
    doc = Document(
        user_id=current_user.id,
        folder_id=folder_id,
        name=final_name,
        description=description,
        fecha_vencimiento=fecha_vencimiento,
        file_path="",  # se setea apenas tengamos el id
        file_mime=mime[:80],
        file_extension=ext,
        file_size_bytes=len(content),
        original_filename=filename[:255],
        file_sha256=sha,
        extracted_text=extracted_text,
        scope=scope,
        bus_id=(bus_id if scope == DocumentScope.UN_BUS else None),
    )
    db.add(doc)
    await db.flush()

    rel_path = await save_document_file(
        user_id=str(current_user.id),
        document_id=doc.id,
        content=content,
        extension=ext,
    )
    doc.file_path = rel_path

    # Crear los DocumentBus para scopes compartidos.
    for bid in bus_links_to_add:
        db.add(DocumentBus(document_id=doc.id, bus_id=bid))

    await db.commit()
    # Recargar con bus_links para serializar
    doc = (
        await db.execute(
            select(Document)
            .where(Document.id == doc.id)
            .options(selectinload(Document.bus_links))
        )
    ).scalar_one()

    # Pre-generar el preview PDF en background para Office docs. Así, cuando
    # el usuario abra el modal, el preview ya estará listo (~2-3s ahorrados).
    schedule_preview_generation(
        document_id=doc.id,
        user_id=doc.user_id,
        source_rel_path=doc.file_path,
        extension=doc.file_extension,
    )

    # Auto-detectar fecha de vencimiento con LLM si el usuario no la puso y el
    # documento tiene texto extraído (Fase 10.4.5). Fire-and-forget — el LLM
    # tarda 1-3s y no queremos bloquear la respuesta del upload.
    # Los PDF sin texto (escaneos del celular, solo imagen) también entran:
    # try_auto_set_expiry les hace OCR con Vision.
    if doc.fecha_vencimiento is None and (
        doc.extracted_text or doc.file_extension == "pdf"
    ):
        schedule_expiry_extraction(doc.id)

    return await _document_to_read(db, current_user, doc)


@router.patch(
    "/documents/{document_id}",
    response_model=DocumentRead,
    dependencies=[Depends(require_csrf)],
)
async def update_document(
    document_id: int,
    payload: DocumentUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DocumentRead:
    """Edita metadata (nombre, descripción, carpeta, scope, buses, vencimiento).
    NO reemplaza el archivo — para eso borra y sube uno nuevo."""
    doc = (
        await db.execute(
            select(Document)
            .where(Document.id == document_id)
            .options(selectinload(Document.bus_links))
        )
    ).scalar_one_or_none()
    if doc is None or doc.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado")

    data = payload.model_dump(exclude_unset=True)

    if "folder_id" in data:
        fid = data["folder_id"]
        if fid is not None:
            folder = await db.get(Folder, fid)
            if folder is None or folder.user_id != current_user.id:
                raise HTTPException(
                    status.HTTP_404_NOT_FOUND, "Carpeta no encontrada"
                )
        doc.folder_id = fid

    for field in ("name", "description", "fecha_vencimiento"):
        if field in data:
            value = data[field]
            if field == "name" and value:
                value = value.strip()
            setattr(doc, field, value)

    # Cambio de scope / buses
    scope_changed = "scope" in data
    new_scope = data.get("scope", doc.scope)
    new_bus_id = data.get("bus_id") if "bus_id" in data else doc.bus_id
    new_bus_ids = data.get("bus_ids", None)

    if scope_changed or "bus_id" in data or new_bus_ids is not None:
        # Resolver y aplicar.
        if new_scope == DocumentScope.UN_BUS:
            if new_bus_id is None:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    "scope=un_bus requiere bus_id",
                )
            bus = await db.get(Bus, new_bus_id)
            if bus is None or bus.user_id != current_user.id:
                raise HTTPException(
                    status.HTTP_404_NOT_FOUND, "Bus no encontrado"
                )
            doc.scope = DocumentScope.UN_BUS
            doc.bus_id = bus.id
            # Limpiar links compartidos previos.
            doc.bus_links.clear()
            await db.flush()
        else:
            doc.scope = new_scope
            doc.bus_id = None
            doc.bus_links.clear()
            await db.flush()
            bus_links_to_add = await _resolve_bus_associations(
                current_user, new_scope, None, new_bus_ids or [], db
            )
            for bid in bus_links_to_add:
                db.add(DocumentBus(document_id=doc.id, bus_id=bid))

    await db.commit()
    doc = (
        await db.execute(
            select(Document)
            .where(Document.id == document_id)
            .options(selectinload(Document.bus_links))
        )
    ).scalar_one()
    return await _document_to_read(db, current_user, doc)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_document(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado")
    # Borrar archivo del disco; la fila va vía la cascade.
    if doc.file_path:
        try:
            await delete_document_file(doc.file_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "No pude borrar archivo del documento %s: %s", doc.id, exc
            )
    # Cleanup del preview PDF cacheado (si existe).
    try:
        await delete_preview_pdf(doc.id, doc.user_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "No pude borrar preview PDF del documento %s: %s", doc.id, exc
        )
    await db.delete(doc)
    await db.commit()


# ─────────────────── Mover una factura a Documentos ───────────────────


@router.post(
    "/documents/from-invoice/{invoice_id}",
    response_model=DocumentMoveResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def move_invoice_to_documents(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    payload: InvoiceToDocumentRequest = Body(default_factory=InvoiceToDocumentRequest),
    db: AsyncSession = Depends(get_db),
) -> DocumentMoveResult:
    """Mueve una factura (archivada o borrador) a Documentos, sin volver a
    subirla: copia los bytes guardados a un Documento nuevo y borra la factura,
    todo en una sola transacción. El archivo viejo se borra después del commit.

    Conflictos (409, `detail` con `error`):
      - `linked_movement`: la factura está registrada como gasto/ingreso y no
        se mandó `linked`. El cliente pregunta y reintenta con `keep` (el
        movimiento queda sin comprobante) o `delete` (se borra el movimiento;
        si es un gasto compartido, se borra para todos los buses).
      - `duplicate`: el mismo archivo ya está en Documentos (salvo `force`).
    """
    # FOR UPDATE: si el celular reintenta mientras este request sigue vivo, el
    # segundo espera y luego da 404 (ya movida) en vez de crear otro Documento.
    invoice = (
        await db.execute(
            select(Invoice).where(Invoice.id == invoice_id).with_for_update()
        )
    ).scalar_one_or_none()
    if invoice is None or invoice.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Factura no encontrada")

    # Si esta factura vino de Documentos, recuperamos lo que Invoice no guarda
    # (vencimiento, carpeta, buses compartidos) — ver move_document_to_invoices.
    raw_meta = invoice.raw_extracted if isinstance(invoice.raw_extracted, dict) else {}
    from_doc = raw_meta.get("_from_document")
    if not isinstance(from_doc, dict):
        from_doc = {}

    # 1) ¿Está registrada como gasto/ingreso? Hay que decidir qué pasa con eso.
    linked_expense: Expense | None = None
    linked_income: ExtraIncome | None = None
    if invoice.expense_id is not None:
        exp = await db.get(Expense, invoice.expense_id)
        if exp is not None and exp.user_id == current_user.id:
            linked_expense = exp
    if invoice.extra_income_id is not None:
        inc = await db.get(ExtraIncome, invoice.extra_income_id)
        if inc is not None and inc.user_id == current_user.id:
            linked_income = inc

    is_linked = invoice.expense_id is not None or invoice.extra_income_id is not None
    if is_linked and payload.linked is None:
        movement_kind = "gasto" if invoice.expense_id is not None else "ingreso"
        movement = linked_expense if movement_kind == "gasto" else linked_income
        fecha = movement.fecha if movement is not None else None
        monto_txt = f"{movement.monto:.2f}" if movement is not None else None
        detalle = ""
        if fecha is not None:
            detalle += f" del {fecha.strftime('%d/%m/%Y')}"
        if monto_txt is not None:
            detalle += f" (S/ {monto_txt})"
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "error": "linked_movement",
                "message": (
                    f"Esta factura está registrada como {movement_kind}{detalle}. "
                    f"¿Qué hacemos con ese {movement_kind}?"
                ),
                "movement_kind": movement_kind,
                "expense_id": invoice.expense_id,
                "extra_income_id": invoice.extra_income_id,
                "fecha": fecha.isoformat() if fecha is not None else None,
                "monto": monto_txt,
            },
        )

    # 2) Carpeta destino (null = raíz).
    target_folder_id = payload.folder_id
    if payload.folder_id is not None:
        folder = await db.get(Folder, payload.folder_id)
        if folder is None or folder.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Carpeta no encontrada")
    elif isinstance(from_doc.get("folder_id"), int):
        # Vuelve a la carpeta donde estaba, si todavía existe y es suya.
        prev_folder = await db.get(Folder, from_doc["folder_id"])
        if prev_folder is not None and prev_folder.user_id == current_user.id:
            target_folder_id = prev_folder.id

    # Vencimiento que tenía como Documento (p. ej. puesto a mano).
    restored_vencimiento: date | None = None
    if isinstance(from_doc.get("fecha_vencimiento"), str):
        try:
            restored_vencimiento = date.fromisoformat(from_doc["fecha_vencimiento"])
        except ValueError:
            restored_vencimiento = None

    # Buses compartidos (varios/todos) que tenía como Documento. Solo si la
    # factura no quedó asignada a UN bus mientras estuvo en Facturas (esa
    # elección es más nueva y gana). Se filtran los buses que ya no son suyos.
    restored_scope: DocumentScope | None = None
    restored_bus_ids: list[int] = []
    prev_scope = from_doc.get("scope")
    if invoice.bus_id is None and prev_scope in (
        DocumentScope.VARIOS_BUSES.value, DocumentScope.TODOS_LOS_BUSES.value,
    ):
        wanted = [b for b in (from_doc.get("bus_ids") or []) if isinstance(b, int)]
        if wanted:
            owned = (
                await db.execute(
                    select(Bus.id)
                    .where(Bus.user_id == current_user.id)
                    .where(Bus.id.in_(wanted))
                )
            ).scalars().all()
            restored_bus_ids = [b for b in wanted if b in set(owned)]
        if restored_bus_ids:
            restored_scope = DocumentScope(prev_scope)

    # 3) Bytes del archivo guardado.
    if not invoice.file_path:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "El archivo original ya no está disponible."
        )
    try:
        content = await read_invoice_bytes(invoice.file_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "El archivo original ya no está disponible."
        ) from exc
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Archivo vacío")

    # 4) Dedupe exacto: ¿el mismo archivo ya está en Documentos?
    sha = invoice.file_sha256 or hashlib.sha256(content).hexdigest()
    if not payload.force:
        existing_doc = (
            await db.execute(
                select(Document)
                .where(Document.user_id == current_user.id)
                .where(Document.file_sha256 == sha)
                .order_by(Document.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_doc is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "error": "duplicate",
                    "message": f"Ya está en Documentos como “{existing_doc.name}”.",
                    "existing_document_id": existing_doc.id,
                    "existing_name": existing_doc.name,
                },
            )

    # 5) Nombre: el que mandó el cliente, o uno armado con el archivo/comprobante.
    #    Si choca con otro documento de la carpeta → "X (1)", "X (2)"...
    requested_name = (payload.name or "").strip()
    # El nombre que tenía como documento (si vino de Documentos) gana sobre el
    # del archivo: "RT 15/03/2026" no sobrevive como nombre de archivo.
    previous_name = from_doc.get("name")
    previous_name = previous_name.strip() if isinstance(previous_name, str) else ""
    base_name = (
        requested_name
        or previous_name
        or document_name_from_invoice(
            invoice.original_filename,
            invoice.emisor_razon_social,
            invoice.serie,
            invoice.numero,
            invoice.id,
        )
    )[:DOCUMENT_NAME_MAX].strip()
    final_name = base_name
    taken = await _find_document_by_name(
        user_id=current_user.id, folder_id=target_folder_id, name=base_name, db=db
    )
    if taken is not None:
        final_name = await _find_available_name(
            user_id=current_user.id,
            folder_id=target_folder_id,
            base_name=base_name,
            db=db,
        )
        if len(final_name) > DOCUMENT_NAME_MAX:
            # Dejamos espacio para el sufijo " (N)".
            final_name = await _find_available_name(
                user_id=current_user.id,
                folder_id=target_folder_id,
                base_name=base_name[: DOCUMENT_NAME_MAX - 10].rstrip(),
                db=db,
            )

    # 6) Extensión y texto (para Sia y para detectar el vencimiento).
    ext = normalize_extension(invoice.original_filename or "", invoice.file_mime)
    if ext == "bin" or len(ext) > 10:
        stored_ext = Path(invoice.file_path).suffix.lstrip(".").lower()
        ext = stored_ext if stored_ext and len(stored_ext) <= 10 else "bin"
    extracted_text = extract_text_from_document(content, extension=ext)
    if not extracted_text:
        raw = invoice.raw_extracted if isinstance(invoice.raw_extracted, dict) else {}
        raw_text = raw.get("raw_text")
        if isinstance(raw_text, str) and raw_text.strip():
            extracted_text = raw_text.strip()

    source_invoice_id = invoice.id
    old_rel_path = invoice.file_path
    new_rel_path: str | None = None
    try:
        doc = Document(
            user_id=current_user.id,
            folder_id=target_folder_id,
            name=final_name,
            description=invoice.notes or invoice.descripcion,
            file_path="",  # se setea apenas tengamos el id
            file_mime=(invoice.file_mime or "application/octet-stream")[:80],
            file_extension=ext,
            file_size_bytes=len(content),
            original_filename=(invoice.original_filename or f"{final_name}.{ext}")[:255],
            file_sha256=sha,
            extracted_text=extracted_text,
            fecha_vencimiento=restored_vencimiento,
            scope=(
                restored_scope
                or (
                    DocumentScope.UN_BUS
                    if invoice.bus_id is not None
                    else DocumentScope.GENERAL
                )
            ),
            bus_id=invoice.bus_id if restored_scope is None else None,
        )
        db.add(doc)
        await db.flush()
        new_doc_id = doc.id
        for bid in restored_bus_ids if restored_scope is not None else []:
            db.add(DocumentBus(document_id=doc.id, bus_id=bid))

        new_rel_path = await save_document_file(
            user_id=str(current_user.id),
            document_id=doc.id,
            content=content,
            extension=ext,
        )
        doc.file_path = new_rel_path

        # Igual que DELETE /api/invoices/{id}?delete_linked=true.
        if payload.linked == "delete":
            if linked_expense is not None:
                await db.delete(linked_expense)
            if linked_income is not None:
                await db.delete(linked_income)

        await db.delete(invoice)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.exception("No se pudo mover la factura %s a Documentos", invoice_id)
        await db.rollback()
        if new_rel_path:
            try:
                await delete_document_file(new_rel_path)
            except Exception as cleanup_exc:  # noqa: BLE001
                logger.warning(
                    "No pude borrar el archivo nuevo %s: %s", new_rel_path, cleanup_exc
                )
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "No se pudo mover la factura. Inténtalo de nuevo.",
        ) from exc

    # Borrar el archivo de la factura después del commit (best-effort).
    if old_rel_path:
        try:
            await delete_invoice_file(old_rel_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "No pude borrar el archivo de la factura movida %s: %s",
                source_invoice_id, exc,
            )

    # Recargar con bus_links para serializar (igual que upload_document).
    doc = (
        await db.execute(
            select(Document)
            .where(Document.id == new_doc_id)
            .options(selectinload(Document.bus_links))
        )
    ).scalar_one()

    schedule_preview_generation(
        document_id=doc.id,
        user_id=doc.user_id,
        source_rel_path=doc.file_path,
        extension=doc.file_extension,
    )
    if doc.fecha_vencimiento is None and (
        doc.extracted_text or doc.file_extension == "pdf"
    ):
        schedule_expiry_extraction(doc.id)

    return DocumentMoveResult(
        document=await _document_to_read(db, current_user, doc),
        source_invoice_id=source_invoice_id,
    )


# ─────────────────── Ubicar un archivo por su hash ───────────────────


@router.get("/locate", response_model=LocateResult)
async def locate_file(
    current_user: Annotated[User, Depends(get_current_user)],
    sha256: str = Query(
        ...,
        pattern="^[0-9a-f]{64}$",
        description="SHA-256 de los bytes del archivo (hex en minúsculas)",
    ),
    db: AsyncSession = Depends(get_db),
) -> LocateResult:
    """Dice dónde vive hoy un archivo del usuario: en Facturas o en Documentos.

    Mover entre módulos no cambia los bytes, así que el sha256 sirve para
    encontrar un archivo que se movió desde otro dispositivo. Busca primero en
    Facturas (las archivadas antes que los borradores; la más nueva primero) y
    después en Documentos. Si no está en ningún lado, todo viene null."""
    inv_row = (
        await db.execute(
            select(
                Invoice.id,
                Invoice.emisor_razon_social,
                Invoice.serie,
                Invoice.numero,
                Invoice.original_filename,
                Invoice.guardada,
            )
            .where(Invoice.user_id == current_user.id)
            .where(Invoice.file_sha256 == sha256)
            .order_by(Invoice.guardada.desc(), Invoice.id.desc())
            .limit(1)
        )
    ).first()
    if inv_row is not None:
        return LocateResult(
            kind="factura",
            id=inv_row.id,
            name=invoice_display_name(
                inv_row.emisor_razon_social,
                inv_row.serie,
                inv_row.numero,
                inv_row.original_filename,
            ),
            guardada=bool(inv_row.guardada),
        )

    doc_row = (
        await db.execute(
            select(Document.id, Document.name)
            .where(Document.user_id == current_user.id)
            .where(Document.file_sha256 == sha256)
            .order_by(Document.id.desc())
            .limit(1)
        )
    ).first()
    if doc_row is not None:
        return LocateResult(kind="documento", id=doc_row.id, name=doc_row.name)

    return LocateResult()


# ─────────────────────── helpers ───────────────────────


async def _resolve_bus_associations(
    current_user: User,
    scope: DocumentScope,
    bus_id: int | None,
    bus_ids: list[int],
    db: AsyncSession,
) -> list[int]:
    """Devuelve la lista de bus_ids para crear filas en document_buses según el
    scope. Valida ownership. Para UN_BUS devuelve [] (la asociación va por
    `Document.bus_id`)."""
    if scope == DocumentScope.UN_BUS:
        if bus_id is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "scope=un_bus requiere bus_id",
            )
        bus = await db.get(Bus, bus_id)
        if bus is None or bus.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
        return []  # se setea como Document.bus_id directo

    if scope == DocumentScope.GENERAL:
        return []

    if scope == DocumentScope.TODOS_LOS_BUSES:
        # Snapshot de todos los buses del usuario al momento de subir.
        rows = (
            await db.execute(select(Bus.id).where(Bus.user_id == current_user.id))
        ).scalars().all()
        return list(rows)

    # VARIOS_BUSES
    if not bus_ids:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "scope=varios_buses requiere bus_ids (al menos uno)",
        )
    seen: set[int] = set()
    for bid in bus_ids:
        if bid in seen:
            continue
        seen.add(bid)
        bus = await db.get(Bus, bid)
        if bus is None or bus.user_id != current_user.id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"Bus id={bid} no encontrado"
            )
    return list(seen)

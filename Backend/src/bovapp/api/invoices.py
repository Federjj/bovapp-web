"""Endpoints REST del módulo de Facturas (Fase 6).

Flujo:
  - POST /api/invoices            → sube archivo, corre OCR, crea Invoice y
                                     devuelve datos extraídos + flags.
  - GET  /api/invoices            → listado con filtros (fechas, montos, tipo, bus).
  - GET  /api/invoices/{id}       → detalle.
  - GET  /api/invoices/{id}/file  → archivo original (imagen/PDF/XML).
  - PATCH /api/invoices/{id}      → editar campos a mano.
  - POST /api/invoices/{id}/register-as-expense → crea Expense vinculado.
  - POST /api/invoices/{id}/register-as-income  → crea ExtraIncome vinculado.
  - DELETE /api/invoices/{id}     → borra factura (y opcionalmente el gasto/ingreso).
  - POST /api/invoices/from-document/{document_id} → mueve un Documento a Facturas.

El archivo original se persiste en disco (no expira) vía services.invoices.
"""
from __future__ import annotations

import hashlib
import logging
import mimetypes
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.api.http_utils import content_disposition
from bovapp.db import get_db
from bovapp.models import (
    BusinessProfile,
    Document,
    DocumentScope,
    Expense,
    Invoice,
    InvoiceFileKind,
    InvoiceKind,
    User,
)
from bovapp.schemas.invoice import (
    InvoiceAttachResult,
    InvoiceMoveResult,
    InvoiceRead,
    InvoiceUpdate,
    InvoiceUploadResult,
    RegisterAsExpenseRequest,
    RegisterAsIncomeRequest,
)
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.document_previews import delete_preview_pdf
from bovapp.services.documents_storage import delete_document_file, read_document_bytes
from bovapp.services.invoices import (
    InvoiceProcessingError,
    analyze_invoice,
    delete_invoice_file,
    register_invoice_as_expense,
    register_invoice_as_income,
    save_invoice_file,
    stream_invoice,
)
from bovapp.services.invoices import _file_kind_from_mime  # type: ignore[attr-defined]
from bovapp.services.reclassify import invoice_filename_from_document

logger = logging.getLogger(__name__)

router = APIRouter()

# Las facturas pueden ser fotos de celular (alta resolución) → margen más amplio.
INVOICE_MAX_BYTES = 15 * 1024 * 1024  # 15 MB

# Extensión por default para guardar en disco según el tipo detectado.
_DEFAULT_EXT: dict[str, str] = {"image": "jpg", "pdf": "pdf", "xml": "xml"}
_DEFAULT_MIME: dict[str, str] = {
    "image": "image/jpeg",
    "pdf": "application/pdf",
    "xml": "application/xml",
}


# ──────────────────────── helpers ────────────────────────


def _apply_extracted_to_invoice(invoice: Invoice, extracted: dict[str, Any]) -> None:
    """Vuelca los datos del OCR en la fila Invoice (campos que conocemos)."""
    invoice.emisor_razon_social = extracted.get("emisor_razon_social")
    invoice.emisor_ruc = extracted.get("emisor_ruc")
    invoice.serie = extracted.get("serie")
    invoice.numero = extracted.get("numero")

    fecha = extracted.get("fecha_factura")
    if fecha:
        try:
            invoice.fecha_factura = date.fromisoformat(str(fecha))
        except ValueError:
            invoice.fecha_factura = None

    monto = extracted.get("monto_total")
    if monto is not None:
        try:
            invoice.monto_total = Decimal(str(monto))
        except (InvalidOperation, ValueError):
            invoice.monto_total = None

    moneda = extracted.get("moneda")
    if moneda:
        invoice.moneda = str(moneda)[:3]

    invoice.descripcion = extracted.get("descripcion")

    conf = extracted.get("confidence")
    if conf is not None:
        try:
            invoice.confidence_score = float(conf)
        except (ValueError, TypeError):
            invoice.confidence_score = None

    invoice.raw_extracted = extracted

    kind = str(extracted.get("kind") or "").lower()
    if kind in ("gasto", "ingreso", "indeterminado"):
        invoice.kind = InvoiceKind(kind)


async def _resolve_invoice_kind(
    db: AsyncSession, invoice: Invoice, extracted: dict[str, Any], user_id
) -> None:
    """Para comprobantes ambiguos (típicamente XML), determina si es gasto o
    ingreso comparando el RUC del emisor/receptor con el RUC del negocio del user.

    - Si NOSOTROS somos el emisor (emisor_ruc == nuestro RUC) → es una VENTA → ingreso.
    - Si NOSOTROS somos el receptor (receptor_ruc == nuestro RUC) → es una COMPRA → gasto.
    """
    if invoice.kind != InvoiceKind.INDETERMINADO:
        return
    bp = (
        await db.execute(
            select(BusinessProfile).where(BusinessProfile.user_id == user_id)
        )
    ).scalar_one_or_none()
    user_ruc = (bp.ruc or "").strip() if bp else ""
    if not user_ruc:
        return
    emisor = (extracted.get("emisor_ruc") or "").strip()
    receptor = (extracted.get("receptor_ruc") or "").strip()
    if emisor and emisor == user_ruc:
        invoice.kind = InvoiceKind.INGRESO
    elif receptor and receptor == user_ruc:
        invoice.kind = InvoiceKind.GASTO


async def _get_owned_invoice(
    invoice_id: int, user: User, db: AsyncSession
) -> Invoice:
    invoice = await db.get(Invoice, invoice_id)
    if invoice is None or invoice.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Factura no encontrada")
    return invoice


async def _find_semantic_duplicates(
    db: AsyncSession, invoice: Invoice
) -> list[Invoice]:
    """Otras facturas del usuario que parecen la misma Y son ANTERIORES a ésta:

      - mismo emisor RUC + serie + número (mismo comprobante), o
      - mismo archivo EXACTO (file_sha256) — cubre el caso de que el OCR haya
        leído el RUC distinto en dos escaneos del mismo papel.

    Detecta tanto archivadas como borradores. Filtro clave: `id < invoice.id`
    (= subidas antes). Razón UX:

      - La factura "duplicada" es siempre la MÁS NUEVA. La antigua es la
        original (subida primero).
      - Si el usuario abre la ORIGINAL, no debe aparecerle el aviso "ésta es
        un duplicado" — porque NO lo es. Sólo las nuevas lo son.
      - Si abre una nueva (un duplicado), el aviso señala los originales
        antiguos para que pueda comparar.

    Antes este filtro no estaba y muestrabamos el aviso en AMBOS sentidos:
    en la original aparecían las nuevas como "duplicados", y en las nuevas
    aparecían las viejas. Confuso. Ahora la dirección es siempre clara:
    *nueva → vieja(s) originales*."""
    conds = []
    if invoice.emisor_ruc and invoice.serie and invoice.numero:
        conds.append(
            and_(
                Invoice.emisor_ruc == invoice.emisor_ruc,
                Invoice.serie == invoice.serie,
                Invoice.numero == invoice.numero,
            )
        )
    if invoice.file_sha256:
        conds.append(Invoice.file_sha256 == invoice.file_sha256)
    if not conds:
        return []
    rows = (
        await db.execute(
            select(Invoice)
            .where(Invoice.user_id == invoice.user_id)
            # id auto-incrementa monotónico → id < N == subida ANTES que N
            .where(Invoice.id < invoice.id)
            .where(or_(*conds))
            .order_by(Invoice.id.desc())
        )
    ).scalars().all()
    return list(rows)


async def _enrich_invoices_with_linked_fecha(
    db: AsyncSession, invoices: list[Invoice]
) -> list[InvoiceRead]:
    """Devuelve InvoiceRead poblando `linked_movement_fecha` con la fecha del
    gasto/ingreso vinculado (la del calendario). Para los no vinculados, queda
    null. Hace dos queries batch (una para expenses, otra para extra_incomes)."""
    from bovapp.models import ExtraIncome

    exp_ids = [i.expense_id for i in invoices if i.expense_id is not None]
    inc_ids = [i.extra_income_id for i in invoices if i.extra_income_id is not None]
    fecha_by_expense: dict[int, Any] = {}
    fecha_by_income: dict[int, Any] = {}
    if exp_ids:
        rows = await db.execute(
            select(Expense.id, Expense.fecha).where(Expense.id.in_(exp_ids))
        )
        fecha_by_expense = {eid: fecha for eid, fecha in rows.all()}
    if inc_ids:
        rows = await db.execute(
            select(ExtraIncome.id, ExtraIncome.fecha).where(
                ExtraIncome.id.in_(inc_ids)
            )
        )
        fecha_by_income = {eid: fecha for eid, fecha in rows.all()}

    out: list[InvoiceRead] = []
    for inv in invoices:
        read = InvoiceRead.model_validate(inv)
        if inv.expense_id is not None:
            read.linked_movement_fecha = fecha_by_expense.get(inv.expense_id)
        elif inv.extra_income_id is not None:
            read.linked_movement_fecha = fecha_by_income.get(inv.extra_income_id)
        out.append(read)
    return out


async def _find_exact_duplicate(
    db: AsyncSession, *, user_id, sha: str, exclude_id: int | None = None
) -> Invoice | None:
    """Factura ARCHIVADA con el mismo archivo exacto (hash). Para bloquear el
    re-subir del mismo comprobante. `exclude_id` salta una factura (ej. la que
    se está reemplazando)."""
    stmt = (
        select(Invoice)
        .where(Invoice.user_id == user_id)
        .where(Invoice.guardada.is_(True))
        .where(Invoice.file_sha256 == sha)
        .order_by(Invoice.id.desc())
        .limit(1)
    )
    if exclude_id is not None:
        stmt = stmt.where(Invoice.id != exclude_id)
    return (await db.execute(stmt)).scalar_one_or_none()


# ──────────────────────── POST (upload + OCR) ────────────────────────


@router.post(
    "",
    response_model=InvoiceUploadResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_invoice(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
    force: bool = Query(
        False,
        description="Si true, sube aunque el archivo sea idéntico a uno ya existente",
    ),
    archive: bool = Query(
        False,
        description="Si true, la factura nace archivada (guardada=True)",
    ),
    db: AsyncSession = Depends(get_db),
) -> InvoiceUploadResult:
    """Sube un comprobante (imagen/PDF/XML), corre el OCR y crea la Invoice.

    El archivo original se guarda persistente. Devuelve los datos extraídos para
    que el frontend muestre la tablita editable y los botones de acción.

    Dedupe: si los bytes coinciden EXACTAMENTE con una factura ya subida (hash
    SHA-256) y no se pasó `force`, no creamos nada ni corremos OCR — devolvemos
    `duplicate_of` para que el frontend pregunte si subir igual.
    """
    content = await file.read()
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Archivo vacío")
    if len(content) > INVOICE_MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo demasiado grande (máximo {INVOICE_MAX_BYTES // (1024 * 1024)} MB)",
        )

    mime = file.content_type or ""
    filename = file.filename or "factura"

    try:
        file_kind = _file_kind_from_mime(mime, filename)
    except InvoiceProcessingError as exc:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)
        ) from exc

    # Dedupe exacto por hash de bytes — ANTES de gastar OCR. Solo comparamos
    # contra facturas ARCHIVADAS (no borradores en proceso).
    sha = hashlib.sha256(content).hexdigest()
    if not force:
        existing = (
            await db.execute(
                select(Invoice)
                .where(Invoice.user_id == current_user.id)
                .where(Invoice.guardada.is_(True))
                .where(Invoice.file_sha256 == sha)
                .order_by(Invoice.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return InvoiceUploadResult(
                invoice=None,
                duplicate_of=InvoiceRead.model_validate(existing),
            )

    effective_mime = mime or _DEFAULT_MIME[file_kind]
    ext = Path(filename).suffix.lstrip(".").lower() or _DEFAULT_EXT[file_kind]

    # 1) Crear la fila primero para tener el id (lo usamos en el nombre del archivo).
    invoice = Invoice(
        user_id=current_user.id,
        file_path="",  # se setea apenas tengamos el id
        file_mime=effective_mime[:80],
        file_kind=InvoiceFileKind(file_kind),
        file_size_bytes=len(content),
        original_filename=filename[:255],
        file_sha256=sha,
        kind=InvoiceKind.INDETERMINADO,
        moneda="PEN",
        # archive=true (celular): nace archivada → aparece en el listado y el
        # job de borradores huérfanos no la toca.
        guardada=archive,
    )
    db.add(invoice)
    await db.flush()  # asigna invoice.id

    # 2) Guardar el archivo en disco persistente.
    rel_path = await save_invoice_file(
        user_id=str(current_user.id),
        invoice_id=invoice.id,
        content=content,
        extension=ext,
    )
    invoice.file_path = rel_path

    # 3) OCR (best-effort: si falla, igual guardamos el archivo y avisamos).
    warning: str | None = None
    extracted: dict[str, Any] = {}
    try:
        extracted = await analyze_invoice(
            content=content, mime=effective_mime, filename=filename
        )
    except InvoiceProcessingError as exc:
        warning = (
            f"No pude leer la factura automáticamente ({exc}). Guardé el archivo; "
            "puedes completar los datos a mano."
        )
        logger.warning("OCR de factura falló (id=%s): %s", invoice.id, exc)
    except Exception as exc:  # noqa: BLE001
        warning = (
            f"Error inesperado leyendo la factura ({exc}). Guardé el archivo; "
            "puedes completar los datos a mano."
        )
        logger.exception("OCR de factura crasheó (id=%s)", invoice.id)

    if extracted:
        _apply_extracted_to_invoice(invoice, extracted)
        await _resolve_invoice_kind(db, invoice, extracted, current_user.id)

    await db.commit()
    await db.refresh(invoice)

    # Dedupe semántico (aviso blando): mismo emisor RUC + serie + número.
    semantic_dupes = await _find_semantic_duplicates(db, invoice)

    return InvoiceUploadResult(
        invoice=InvoiceRead.model_validate(invoice),
        extracted=extracted,
        needs_date=invoice.fecha_factura is None,
        needs_bus=invoice.bus_id is None,
        sugerencia_categoria=extracted.get("sugerencia_categoria"),
        notas_ocr=extracted.get("notas_ocr"),
        warning=warning,
        possible_duplicates=[
            InvoiceRead.model_validate(d) for d in semantic_dupes
        ],
    )


# ──────────────────────── Adjuntar factura a un gasto existente ────────────────────────


@router.post(
    "/attach-to-expense/{expense_id}",
    response_model=InvoiceAttachResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def attach_invoice_to_expense(
    expense_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
    force: bool = Query(False, description="Adjuntar aunque el archivo ya exista"),
    replace: bool = Query(False, description="Reemplazar la factura ya vinculada"),
    db: AsyncSession = Depends(get_db),
) -> InvoiceAttachResult:
    """Sube una factura y la vincula a un GASTO ya existente (Fase 9.3).

    Caso de uso: el gasto se registró por voz/manual sin factura, y después el
    usuario sube la foto del comprobante. Crea la Invoice (archivada, con OCR),
    la vincula al gasto, y NO crea un gasto nuevo (evita duplicar el monto).

    `replace=true` reemplaza la factura ya vinculada (borra la anterior).
    Si el archivo es idéntico a otra factura guardada y `force=false`, no crea
    nada: devuelve `duplicate_of` para que el frontend pregunte.
    """
    expense = await db.get(Expense, expense_id)
    if expense is None or expense.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")

    # Un gasto tiene a lo sumo una factura.
    existing = (
        await db.execute(
            select(Invoice).where(Invoice.expense_id == expense_id).limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None and not replace:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Este gasto ya tiene una factura vinculada (#{existing.id}).",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Archivo vacío")
    if len(content) > INVOICE_MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo demasiado grande (máximo {INVOICE_MAX_BYTES // (1024 * 1024)} MB)",
        )

    mime = file.content_type or ""
    filename = file.filename or "factura"
    try:
        file_kind = _file_kind_from_mime(mime, filename)
    except InvoiceProcessingError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from exc

    effective_mime = mime or _DEFAULT_MIME[file_kind]
    ext = Path(filename).suffix.lstrip(".").lower() or _DEFAULT_EXT[file_kind]
    sha = hashlib.sha256(content).hexdigest()

    # Dedupe exacto por hash (excluye la que vamos a reemplazar). Si hay una
    # idéntica y no se forzó, avisamos sin tocar nada.
    if not force:
        dup = await _find_exact_duplicate(
            db,
            user_id=current_user.id,
            sha=sha,
            exclude_id=existing.id if existing is not None else None,
        )
        if dup is not None:
            enriched = (await _enrich_invoices_with_linked_fecha(db, [dup]))[0]
            return InvoiceAttachResult(duplicate_of=enriched)

    # Si estamos reemplazando, borramos la factura anterior (fila + archivo).
    if existing is not None:
        if existing.file_path:
            await delete_invoice_file(existing.file_path)
        await db.delete(existing)
        await db.flush()

    # La factura nace ARCHIVADA y vinculada al gasto. Es un comprobante de gasto.
    invoice = Invoice(
        user_id=current_user.id,
        file_path="",
        file_mime=effective_mime[:80],
        file_kind=InvoiceFileKind(file_kind),
        file_size_bytes=len(content),
        original_filename=filename[:255],
        file_sha256=sha,
        kind=InvoiceKind.GASTO,
        moneda="PEN",
        guardada=True,
        expense_id=expense.id,
        bus_id=expense.bus_id,
    )
    db.add(invoice)
    await db.flush()

    rel_path = await save_invoice_file(
        user_id=str(current_user.id),
        invoice_id=invoice.id,
        content=content,
        extension=ext,
    )
    invoice.file_path = rel_path

    # OCR best-effort para archivar los datos del comprobante (no toca el gasto).
    try:
        extracted = await analyze_invoice(
            content=content, mime=effective_mime, filename=filename
        )
        if extracted:
            _apply_extracted_to_invoice(invoice, extracted)
    except (InvoiceProcessingError, Exception) as exc:  # noqa: BLE001
        logger.warning("OCR falló al adjuntar factura al gasto %s: %s", expense_id, exc)

    # El comprobante pertenece a un gasto → siempre kind=gasto, vinculado y archivado.
    invoice.kind = InvoiceKind.GASTO
    invoice.expense_id = expense.id
    invoice.guardada = True

    await db.commit()
    await db.refresh(invoice)
    return InvoiceAttachResult(invoice=InvoiceRead.model_validate(invoice))


@router.post(
    "/attach-to-income/{income_id}",
    response_model=InvoiceAttachResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def attach_invoice_to_income(
    income_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
    force: bool = Query(False, description="Adjuntar aunque el archivo ya exista"),
    replace: bool = Query(False, description="Reemplazar la factura ya vinculada"),
    db: AsyncSession = Depends(get_db),
) -> InvoiceAttachResult:
    """Sube una factura y la vincula a un INGRESO extra ya existente (Fase 9.5).

    `replace=true` reemplaza la factura ya vinculada; si el archivo es idéntico
    a otra guardada y `force=false`, devuelve `duplicate_of` sin crear nada."""
    from bovapp.models import ExtraIncome

    income = await db.get(ExtraIncome, income_id)
    if income is None or income.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso no encontrado")

    existing = (
        await db.execute(
            select(Invoice).where(Invoice.extra_income_id == income_id).limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None and not replace:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Este ingreso ya tiene una factura vinculada (#{existing.id}).",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Archivo vacío")
    if len(content) > INVOICE_MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo demasiado grande (máximo {INVOICE_MAX_BYTES // (1024 * 1024)} MB)",
        )

    mime = file.content_type or ""
    filename = file.filename or "factura"
    try:
        file_kind = _file_kind_from_mime(mime, filename)
    except InvoiceProcessingError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from exc

    effective_mime = mime or _DEFAULT_MIME[file_kind]
    ext = Path(filename).suffix.lstrip(".").lower() or _DEFAULT_EXT[file_kind]
    sha = hashlib.sha256(content).hexdigest()

    if not force:
        dup = await _find_exact_duplicate(
            db,
            user_id=current_user.id,
            sha=sha,
            exclude_id=existing.id if existing is not None else None,
        )
        if dup is not None:
            enriched = (await _enrich_invoices_with_linked_fecha(db, [dup]))[0]
            return InvoiceAttachResult(duplicate_of=enriched)

    if existing is not None:
        if existing.file_path:
            await delete_invoice_file(existing.file_path)
        await db.delete(existing)
        await db.flush()

    invoice = Invoice(
        user_id=current_user.id,
        file_path="",
        file_mime=effective_mime[:80],
        file_kind=InvoiceFileKind(file_kind),
        file_size_bytes=len(content),
        original_filename=filename[:255],
        file_sha256=sha,
        kind=InvoiceKind.INGRESO,
        moneda="PEN",
        guardada=True,
        extra_income_id=income.id,
        bus_id=income.bus_id,
    )
    db.add(invoice)
    await db.flush()

    rel_path = await save_invoice_file(
        user_id=str(current_user.id),
        invoice_id=invoice.id,
        content=content,
        extension=ext,
    )
    invoice.file_path = rel_path

    try:
        extracted = await analyze_invoice(
            content=content, mime=effective_mime, filename=filename
        )
        if extracted:
            _apply_extracted_to_invoice(invoice, extracted)
    except (InvoiceProcessingError, Exception) as exc:  # noqa: BLE001
        logger.warning("OCR falló al adjuntar factura al ingreso %s: %s", income_id, exc)

    invoice.kind = InvoiceKind.INGRESO
    invoice.extra_income_id = income.id
    invoice.guardada = True

    await db.commit()
    await db.refresh(invoice)
    return InvoiceAttachResult(invoice=InvoiceRead.model_validate(invoice))


# ──────────────────────── Mover un Documento a Facturas ────────────────────────


def _document_restore_meta(doc: Document) -> dict[str, Any]:
    """Lo que Invoice no guarda de un Documento (nombre, vencimiento, carpeta,
    buses compartidos), para restaurarlo si vuelve a Documentos."""
    return {
        "name": doc.name,
        "fecha_vencimiento": (
            doc.fecha_vencimiento.isoformat() if doc.fecha_vencimiento else None
        ),
        "folder_id": doc.folder_id,
        "scope": doc.scope.value if doc.scope is not None else None,
        "bus_ids": [link.bus_id for link in (doc.bus_links or [])],
    }


async def _cleanup_moved_document_files(
    document_id: int, user_id: Any, rel_path: str | None
) -> None:
    """Borra el archivo y el preview de un documento ya borrado de la BD
    (best-effort, después del commit)."""
    if rel_path:
        try:
            await delete_document_file(rel_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "No pude borrar el archivo del documento movido %s: %s", document_id, exc
            )
    try:
        await delete_preview_pdf(document_id, user_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "No pude borrar el preview del documento movido %s: %s", document_id, exc
        )


@router.post(
    "/from-document/{document_id}",
    response_model=InvoiceMoveResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def move_document_to_invoices(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    force: bool = Query(
        False,
        description="Mover aunque el mismo archivo ya esté archivado en Facturas",
    ),
    remove_source: bool = Query(
        False,
        description=(
            "Si el mismo archivo ya está en Facturas: quitar el documento y "
            "guardar su vencimiento/carpeta/buses en esa factura"
        ),
    ),
    db: AsyncSession = Depends(get_db),
) -> InvoiceMoveResult:
    """Mueve un Documento de la biblioteca a Facturas, sin volver a subirlo.

    Copia los bytes guardados a una factura nueva (archivada), corre el OCR y
    borra el documento — todo en una sola transacción. El archivo viejo y su
    preview se borran después del commit (best-effort).

    Si el mismo archivo (hash) ya está archivado en Facturas y no se pasó
    `force`, no se toca nada: devuelve `duplicate_of` y el documento queda
    (el cliente pregunta si quitarlo de Documentos). Con `remove_source=true`
    se borra el documento y sus datos quedan guardados en esa factura.

    Una segunda llamada con el mismo id da 404 (ya se movió); el cliente puede
    ubicar el archivo con GET /api/library/locate?sha256=...
    """
    # FOR UPDATE: el OCR corre dentro de este request (~5-15 s). Si el celular
    # tira timeout y el usuario reintenta, el segundo request espera acá y, al
    # terminar el primero, ya no encuentra el documento (404 → el cliente lo
    # ubica con /locate) en vez de crear una SEGUNDA factura idéntica.
    # bus_links se carga ya (en async no se puede leer perezoso después).
    doc = (
        await db.execute(
            select(Document)
            .where(Document.id == document_id)
            .options(selectinload(Document.bus_links))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if doc is None or doc.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado")

    # Nombre de archivo de la factura = nombre del documento + extensión, así el
    # nombre sobrevive si después se devuelve a Documentos.
    invoice_filename = invoice_filename_from_document(doc.name, doc.file_extension)
    try:
        file_kind = _file_kind_from_mime(doc.file_mime or "", invoice_filename)
    except InvoiceProcessingError as exc:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Solo fotos, PDF o XML se pueden pasar a Facturas.",
        ) from exc

    if not doc.file_path:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "El archivo original ya no está disponible."
        )
    try:
        content = await read_document_bytes(doc.file_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "El archivo original ya no está disponible."
        ) from exc
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Archivo vacío")
    if len(content) > INVOICE_MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo demasiado grande (máximo {INVOICE_MAX_BYTES // (1024 * 1024)} MB)",
        )

    sha = doc.file_sha256 or hashlib.sha256(content).hexdigest()

    # Dedupe exacto contra facturas ARCHIVADAS: no se crea nada ni se borra el
    # documento.
    if not force:
        dup = await _find_exact_duplicate(db, user_id=current_user.id, sha=sha)
        if dup is not None and remove_source:
            # "Ya está en Facturas, quítalo de Documentos": antes el cliente
            # hacía un DELETE del documento y se perdían su vencimiento, carpeta
            # y buses para siempre. Se guardan en la factura existente (si no
            # traía ya los suyos) para restaurarlos si vuelve a Documentos.
            raw = dup.raw_extracted if isinstance(dup.raw_extracted, dict) else {}
            if not isinstance(raw.get("_from_document"), dict):
                dup.raw_extracted = {**raw, "_from_document": _document_restore_meta(doc)}
            source_document_id = doc.id
            source_user_id = doc.user_id
            old_rel_path = doc.file_path
            await db.delete(doc)
            await db.commit()
            await db.refresh(dup)
            await _cleanup_moved_document_files(
                source_document_id, source_user_id, old_rel_path
            )
            enriched = (await _enrich_invoices_with_linked_fecha(db, [dup]))[0]
            return InvoiceMoveResult(
                invoice=enriched,
                duplicate_of=enriched,
                source_document_id=source_document_id,
            )
        if dup is not None:
            enriched = (await _enrich_invoices_with_linked_fecha(db, [dup]))[0]
            return InvoiceMoveResult(
                invoice=None,
                duplicate_of=enriched,
                source_document_id=doc.id,
            )

    # Los documentos suben muchas veces con MIME genérico (octet-stream): para
    # el OCR usamos el de la extensión.
    effective_mime = doc.file_mime or ""
    if not effective_mime or effective_mime == "application/octet-stream":
        effective_mime = (
            mimetypes.guess_type(invoice_filename)[0] or _DEFAULT_MIME[file_kind]
        )

    source_document_id = doc.id
    source_user_id = doc.user_id
    old_rel_path = doc.file_path
    new_rel_path: str | None = None
    warning: str | None = None
    extracted: dict[str, Any] = {}
    try:
        # La factura nace ARCHIVADA: el usuario eligió moverla a Facturas.
        # Los scopes compartidos (varios/todos los buses) quedan sin bus.
        invoice = Invoice(
            user_id=current_user.id,
            file_path="",
            file_mime=effective_mime[:80],
            file_kind=InvoiceFileKind(file_kind),
            file_size_bytes=len(content),
            original_filename=invoice_filename,
            file_sha256=sha,
            kind=InvoiceKind.INDETERMINADO,
            moneda="PEN",
            guardada=True,
            bus_id=doc.bus_id if doc.scope == DocumentScope.UN_BUS else None,
            notes=doc.description,
        )
        db.add(invoice)
        await db.flush()  # asigna invoice.id

        new_rel_path = await save_invoice_file(
            user_id=str(current_user.id),
            invoice_id=invoice.id,
            content=content,
            extension=doc.file_extension,
        )
        invoice.file_path = new_rel_path

        # OCR best-effort (mismos avisos que el upload).
        try:
            extracted = await analyze_invoice(
                content=content, mime=effective_mime, filename=invoice_filename
            )
        except InvoiceProcessingError as exc:
            warning = (
                f"No pude leer la factura automáticamente ({exc}). Guardé el archivo; "
                "puedes completar los datos a mano."
            )
            logger.warning("OCR de factura falló (id=%s): %s", invoice.id, exc)
        except Exception as exc:  # noqa: BLE001
            warning = (
                f"Error inesperado leyendo la factura ({exc}). Guardé el archivo; "
                "puedes completar los datos a mano."
            )
            logger.exception("OCR de factura crasheó (id=%s)", invoice.id)

        if extracted:
            _apply_extracted_to_invoice(invoice, extracted)
            await _resolve_invoice_kind(db, invoice, extracted, current_user.id)

        # Lo que Invoice no tiene (vencimiento puesto a mano, carpeta, buses
        # compartidos) se guarda aparte para RESTAURARLO si el usuario la
        # devuelve a Documentos: si no, "cambiar de tipo" no era reversible y
        # el aviso del SOAT se perdía para siempre. Va DESPUÉS del OCR (que
        # reescribe raw_extracted) y como dict NUEVO para que el JSON se guarde.
        invoice.raw_extracted = {
            **(invoice.raw_extracted if isinstance(invoice.raw_extracted, dict) else {}),
            "_from_document": _document_restore_meta(doc),
        }

        # Borrar el documento en la MISMA transacción. document_buses y las
        # notificaciones de vencimiento se van por cascade.
        await db.delete(doc)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.exception("No se pudo mover el documento %s a Facturas", document_id)
        await db.rollback()
        if new_rel_path:
            try:
                await delete_invoice_file(new_rel_path)
            except Exception as cleanup_exc:  # noqa: BLE001
                logger.warning(
                    "No pude borrar el archivo nuevo %s: %s", new_rel_path, cleanup_exc
                )
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "No se pudo mover el documento. Inténtalo de nuevo.",
        ) from exc

    await db.refresh(invoice)

    await _cleanup_moved_document_files(source_document_id, source_user_id, old_rel_path)

    semantic_dupes = await _find_semantic_duplicates(db, invoice)

    return InvoiceMoveResult(
        invoice=InvoiceRead.model_validate(invoice),
        extracted=extracted,
        needs_date=invoice.fecha_factura is None,
        needs_bus=invoice.bus_id is None,
        sugerencia_categoria=extracted.get("sugerencia_categoria"),
        notas_ocr=extracted.get("notas_ocr"),
        warning=warning,
        possible_duplicates=[
            InvoiceRead.model_validate(d) for d in semantic_dupes
        ],
        source_document_id=source_document_id,
    )


# ──────────── Vincular una factura YA SUBIDA (sin registro) a un gasto/ingreso ────────────


@router.post(
    "/{invoice_id}/link-to-expense/{expense_id}",
    response_model=InvoiceRead,
    dependencies=[Depends(require_csrf)],
)
async def link_invoice_to_expense(
    invoice_id: int,
    expense_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    replace: bool = Query(
        False, description="Reemplaza la factura ya vinculada al gasto (la borra)"
    ),
    db: AsyncSession = Depends(get_db),
) -> InvoiceRead:
    """Vincula una factura ya existente (sin gasto/ingreso) a un gasto existente.

    Caso de uso: el usuario intentó subir una factura desde el calendario y se
    detectó que ya estaba en la BD pero sin vincular — en vez de subir un
    duplicado, vinculamos la existente a este gasto.

    Si el gasto YA tiene una factura vinculada y `replace=True`, borra la
    anterior (fila + archivo) antes de vincular la nueva."""
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    if invoice.expense_id is not None or invoice.extra_income_id is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Esta factura ya está vinculada a un movimiento.",
        )
    expense = await db.get(Expense, expense_id)
    if expense is None or expense.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")
    other = (
        await db.execute(
            select(Invoice).where(Invoice.expense_id == expense_id).limit(1)
        )
    ).scalar_one_or_none()
    if other is not None:
        if not replace:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Este gasto ya tiene una factura vinculada (#{other.id}).",
            )
        # Reemplazar: borrar la anterior (fila + archivo) antes de vincular.
        if other.file_path:
            await delete_invoice_file(other.file_path)
        await db.delete(other)
        await db.flush()
    invoice.expense_id = expense.id
    invoice.bus_id = expense.bus_id
    invoice.kind = InvoiceKind.GASTO
    invoice.guardada = True
    await db.commit()
    await db.refresh(invoice)
    return InvoiceRead.model_validate(invoice)


@router.post(
    "/{invoice_id}/link-to-income/{income_id}",
    response_model=InvoiceRead,
    dependencies=[Depends(require_csrf)],
)
async def link_invoice_to_income(
    invoice_id: int,
    income_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    replace: bool = Query(
        False, description="Reemplaza la factura ya vinculada al ingreso (la borra)"
    ),
    db: AsyncSession = Depends(get_db),
) -> InvoiceRead:
    """Vincula una factura existente (sin movimiento) a un ingreso extra existente.

    Si `replace=True` y el ingreso ya tiene factura, borra la anterior primero."""
    from bovapp.models import ExtraIncome

    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    if invoice.expense_id is not None or invoice.extra_income_id is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Esta factura ya está vinculada a un movimiento.",
        )
    income = await db.get(ExtraIncome, income_id)
    if income is None or income.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso no encontrado")
    other = (
        await db.execute(
            select(Invoice).where(Invoice.extra_income_id == income_id).limit(1)
        )
    ).scalar_one_or_none()
    if other is not None:
        if not replace:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Este ingreso ya tiene una factura vinculada (#{other.id}).",
            )
        if other.file_path:
            await delete_invoice_file(other.file_path)
        await db.delete(other)
        await db.flush()
    invoice.extra_income_id = income.id
    invoice.bus_id = income.bus_id
    invoice.kind = InvoiceKind.INGRESO
    invoice.guardada = True
    await db.commit()
    await db.refresh(invoice)
    return InvoiceRead.model_validate(invoice)


# ──────────────────────── GET (listado + detalle) ────────────────────────


@router.get("", response_model=list[InvoiceRead])
async def list_invoices(
    current_user: Annotated[User, Depends(get_current_user)],
    kind: InvoiceKind | None = Query(None, description="Filtra gasto/ingreso/indeterminado"),
    bus_id: int | None = Query(None),
    emisor_ruc: str | None = Query(None),
    subida_desde: date | None = Query(None, description="fecha_subida >= (YYYY-MM-DD)"),
    subida_hasta: date | None = Query(None, description="fecha_subida <= (YYYY-MM-DD)"),
    fecha_desde: date | None = Query(None, description="fecha_factura >= (YYYY-MM-DD)"),
    fecha_hasta: date | None = Query(None, description="fecha_factura <= (YYYY-MM-DD)"),
    monto_min: Decimal | None = Query(None, ge=0),
    monto_max: Decimal | None = Query(None, ge=0),
    unlinked: bool | None = Query(
        None,
        description="true=solo facturas sin vincular a un gasto/ingreso",
    ),
    db: AsyncSession = Depends(get_db),
) -> list[Invoice]:
    stmt = (
        select(Invoice)
        .where(Invoice.user_id == current_user.id)
        .where(Invoice.guardada.is_(True))  # los borradores no aparecen en el listado
        .order_by(Invoice.fecha_subida.desc(), Invoice.id.desc())
    )
    if kind is not None:
        stmt = stmt.where(Invoice.kind == kind)
    if bus_id is not None:
        stmt = stmt.where(Invoice.bus_id == bus_id)
    if unlinked is True:
        stmt = stmt.where(Invoice.expense_id.is_(None)).where(
            Invoice.extra_income_id.is_(None)
        )
    elif unlinked is False:
        stmt = stmt.where(
            or_(
                Invoice.expense_id.is_not(None),
                Invoice.extra_income_id.is_not(None),
            )
        )
    if emisor_ruc:
        stmt = stmt.where(Invoice.emisor_ruc == emisor_ruc)
    if subida_desde is not None:
        stmt = stmt.where(func.date(Invoice.fecha_subida) >= subida_desde)
    if subida_hasta is not None:
        stmt = stmt.where(func.date(Invoice.fecha_subida) <= subida_hasta)
    if fecha_desde is not None:
        stmt = stmt.where(Invoice.fecha_factura >= fecha_desde)
    if fecha_hasta is not None:
        stmt = stmt.where(Invoice.fecha_factura <= fecha_hasta)
    if monto_min is not None:
        stmt = stmt.where(Invoice.monto_total >= monto_min)
    if monto_max is not None:
        stmt = stmt.where(Invoice.monto_total <= monto_max)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get("/for-movement", response_model=InvoiceRead | None)
async def get_invoice_for_movement(
    current_user: Annotated[User, Depends(get_current_user)],
    expense_id: int | None = Query(None),
    extra_income_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> Invoice | None:
    """Devuelve la factura vinculada a un gasto/ingreso (o null si no tiene)."""
    if expense_id is None and extra_income_id is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Pasa expense_id o extra_income_id",
        )
    stmt = select(Invoice).where(Invoice.user_id == current_user.id)
    if expense_id is not None:
        stmt = stmt.where(Invoice.expense_id == expense_id)
    else:
        stmt = stmt.where(Invoice.extra_income_id == extra_income_id)
    return (await db.execute(stmt.limit(1))).scalar_one_or_none()


@router.get("/{invoice_id}", response_model=InvoiceRead)
async def get_invoice(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Invoice:
    return await _get_owned_invoice(invoice_id, current_user, db)


@router.get("/{invoice_id}/duplicates", response_model=list[InvoiceRead])
async def get_invoice_duplicates(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> list[InvoiceRead]:
    """Otras facturas que parecen la misma (RUC+serie+número o mismo archivo).

    Cada InvoiceRead trae `linked_movement_fecha` con la fecha del gasto/ingreso
    vinculado (null si no está registrada en el calendario)."""
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    dupes = await _find_semantic_duplicates(db, invoice)
    return await _enrich_invoices_with_linked_fecha(db, dupes)


@router.get("/{invoice_id}/file")
async def get_invoice_file(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Devuelve el archivo original (imagen/PDF/XML) para preview/descarga.

    Streamea desde el object storage (R2 en prod, disco local en dev) — el
    cliente nunca habla directo con R2, mantenemos el control de auth.
    """
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    if not invoice.file_path:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "El archivo original ya no está disponible"
        )
    try:
        chunks = await stream_invoice(invoice.file_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "El archivo original ya no está disponible"
        ) from exc
    # `inline` para que el browser lo MUESTRE (imagen/PDF) en vez de descargarlo.
    return StreamingResponse(
        chunks,
        media_type=invoice.file_mime or "application/octet-stream",
        headers={
            "Content-Disposition": content_disposition(
                invoice.original_filename, inline=True
            ),
            "Cache-Control": "private, max-age=300",
        },
    )


# ──────────────────────── PATCH (edición manual) ────────────────────────


@router.patch(
    "/{invoice_id}",
    response_model=InvoiceRead,
    dependencies=[Depends(require_csrf)],
)
async def update_invoice(
    invoice_id: int,
    payload: InvoiceUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Invoice:
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    data = payload.model_dump(exclude_unset=True)

    # Si cambia el bus, validar que sea del usuario.
    if "bus_id" in data and data["bus_id"] is not None:
        from bovapp.models import Bus

        bus = await db.get(Bus, data["bus_id"])
        if bus is None or bus.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    for field, value in data.items():
        setattr(invoice, field, value)
    await db.commit()
    await db.refresh(invoice)
    return invoice


# ──────────────────────── Registrar como gasto / ingreso ────────────────────────


@router.post(
    "/{invoice_id}/register-as-expense",
    response_model=InvoiceRead,
    dependencies=[Depends(require_csrf)],
)
async def register_as_expense(
    invoice_id: int,
    payload: RegisterAsExpenseRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Invoice:
    """Crea un Expense a partir de la factura y los vincula."""
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    bus_shares = (
        [(b.bus_id, b.monto_parte) for b in payload.buses] if payload.buses else None
    )
    try:
        await register_invoice_as_expense(
            db,
            invoice=invoice,
            bus_id=payload.bus_id,
            fecha=payload.fecha,
            descripcion=payload.descripcion,
            monto=payload.monto,
            categoria=payload.categoria,
            scope=payload.scope,
            bus_shares=bus_shares,
            created_by="factura",
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return invoice


@router.post(
    "/{invoice_id}/register-as-income",
    response_model=InvoiceRead,
    dependencies=[Depends(require_csrf)],
)
async def register_as_income(
    invoice_id: int,
    payload: RegisterAsIncomeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Invoice:
    """Crea un ExtraIncome a partir de la factura y los vincula."""
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    try:
        await register_invoice_as_income(
            db,
            invoice=invoice,
            bus_id=payload.bus_id,
            fecha=payload.fecha,
            descripcion=payload.descripcion,
            monto=payload.monto,
            created_by="factura",
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return invoice


# ──────────────────────── DELETE ────────────────────────


@router.delete(
    "/{invoice_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_invoice(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    delete_linked: bool = Query(
        False,
        description="Si true, borra también el gasto/ingreso vinculado (si existe)",
    ),
    db: AsyncSession = Depends(get_db),
) -> None:
    invoice = await _get_owned_invoice(invoice_id, current_user, db)

    if delete_linked:
        from bovapp.models import Expense, ExtraIncome

        if invoice.expense_id is not None:
            exp = await db.get(Expense, invoice.expense_id)
            if exp is not None and exp.user_id == current_user.id:
                await db.delete(exp)
        if invoice.extra_income_id is not None:
            inc = await db.get(ExtraIncome, invoice.extra_income_id)
            if inc is not None and inc.user_id == current_user.id:
                await db.delete(inc)

    rel_path = invoice.file_path
    await db.delete(invoice)
    await db.commit()

    # Borrar el archivo físico después del commit (best-effort).
    if rel_path:
        try:
            await delete_invoice_file(rel_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("No pude borrar el archivo de factura %s: %s", rel_path, exc)

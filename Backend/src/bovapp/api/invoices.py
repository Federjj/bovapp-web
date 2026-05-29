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

El archivo original se persiste en disco (no expira) vía services.invoices.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import BusinessProfile, Invoice, InvoiceFileKind, InvoiceKind, User
from bovapp.schemas.invoice import (
    InvoiceRead,
    InvoiceUpdate,
    InvoiceUploadResult,
    RegisterAsExpenseRequest,
    RegisterAsIncomeRequest,
)
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.invoices import (
    InvoiceProcessingError,
    analyze_invoice,
    delete_invoice_file,
    get_invoice_file_path,
    register_invoice_as_expense,
    register_invoice_as_income,
    save_invoice_file,
)
from bovapp.services.invoices import _file_kind_from_mime  # type: ignore[attr-defined]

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
    """Otras facturas del usuario con el MISMO emisor RUC + serie + número.

    Solo aplica si los tres campos están presentes (las boletas sin serie/número
    no se comparan entre sí, para evitar falsos positivos)."""
    if not (invoice.emisor_ruc and invoice.serie and invoice.numero):
        return []
    rows = (
        await db.execute(
            select(Invoice)
            .where(Invoice.user_id == invoice.user_id)
            .where(Invoice.id != invoice.id)
            .where(Invoice.guardada.is_(True))  # solo archivadas, no borradores
            .where(Invoice.emisor_ruc == invoice.emisor_ruc)
            .where(Invoice.serie == invoice.serie)
            .where(Invoice.numero == invoice.numero)
            .order_by(Invoice.id.desc())
        )
    ).scalars().all()
    return list(rows)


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
    )
    db.add(invoice)
    await db.flush()  # asigna invoice.id

    # 2) Guardar el archivo en disco persistente.
    rel_path = save_invoice_file(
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
            "podés completar los datos a mano."
        )
        logger.warning("OCR de factura falló (id=%s): %s", invoice.id, exc)
    except Exception as exc:  # noqa: BLE001
        warning = (
            f"Error inesperado leyendo la factura ({exc}). Guardé el archivo; "
            "podés completar los datos a mano."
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
) -> list[Invoice]:
    """Otras facturas con el mismo emisor RUC + serie + número (posible duplicado).

    Se recalcula en vivo para que el aviso aparezca también al reabrir una
    factura desde el listado (no solo justo después de subirla)."""
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    return await _find_semantic_duplicates(db, invoice)


@router.get("/{invoice_id}/file")
async def get_invoice_file(
    invoice_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Devuelve el archivo original (imagen/PDF/XML) para preview/descarga."""
    invoice = await _get_owned_invoice(invoice_id, current_user, db)
    abs_path = get_invoice_file_path(invoice.file_path)
    if not abs_path.exists():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "El archivo original ya no está disponible"
        )
    # `inline` para que el browser lo MUESTRE (imagen/PDF) en vez de descargarlo.
    # Sin pasar `filename` a FileResponse (que forzaría attachment) — seteamos el
    # Content-Disposition a mano.
    safe_name = invoice.original_filename.replace('"', "")
    return FileResponse(
        path=str(abs_path),
        media_type=invoice.file_mime or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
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
    try:
        await register_invoice_as_expense(
            db,
            invoice=invoice,
            bus_id=payload.bus_id,
            fecha=payload.fecha,
            descripcion=payload.descripcion,
            monto=payload.monto,
            categoria=payload.categoria,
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
            delete_invoice_file(rel_path)
        except OSError as exc:
            logger.warning("No pude borrar el archivo de factura %s: %s", rel_path, exc)

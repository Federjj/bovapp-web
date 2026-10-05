"""Schemas Pydantic para el módulo de Facturas (Fase 6).

`InvoiceRead` es lo que devolvemos al frontend (lista + detalle). No exponemos
`file_path` (es interno); el archivo se sirve vía `GET /api/invoices/{id}/file`.

`InvoiceUploadResult` es la respuesta especial del POST: incluye el Invoice
recién creado + los datos crudos extraídos por el OCR + flags que el frontend
(y Sia) usan para decidir qué preguntar (¿falta fecha? ¿falta bus?).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from bovapp.models.expense import ExpenseCategory, ExpenseScope
from bovapp.models.invoice import InvoiceFileKind, InvoiceKind


class InvoiceRead(BaseModel):
    """Vista de una factura para listado y detalle."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    file_kind: InvoiceFileKind
    file_mime: str
    file_size_bytes: int
    original_filename: str
    kind: InvoiceKind
    emisor_razon_social: str | None = None
    emisor_ruc: str | None = None
    serie: str | None = None
    numero: str | None = None
    fecha_factura: date | None = None
    fecha_subida: datetime
    monto_total: Decimal | None = None
    moneda: str
    descripcion: str | None = None
    confidence_score: float | None = None
    bus_id: int | None = None
    expense_id: int | None = None
    extra_income_id: int | None = None
    notes: str | None = None
    guardada: bool = False
    created_at: datetime
    updated_at: datetime
    # Fecha del gasto/ingreso vinculado (la del calendario). Solo se popula en
    # vistas que la necesitan (ej. listado de posibles duplicados); None por
    # defecto. No coincide siempre con `fecha_factura`.
    linked_movement_fecha: date | None = None


class InvoiceUploadResult(BaseModel):
    """Respuesta del POST /api/invoices.

    `extracted` es el dict crudo del OCR (incluye items, sugerencia_categoria,
    notas_ocr, confidence) para que el frontend muestre la tablita editable.
    Los flags ayudan a Sia/UI a decidir qué pedir.

    Dedupe:
      - `duplicate_of`: si se detectó que es EXACTAMENTE el mismo archivo (hash)
        que una factura ya subida y NO se forzó, `invoice` viene en null y acá
        va la factura existente. El frontend pregunta si subir igual (force).
      - `possible_duplicates`: facturas con el mismo emisor RUC + serie + número
        (posible re-foto del mismo comprobante). Es un aviso blando — la factura
        SÍ se creó.
    """

    invoice: InvoiceRead | None = None
    extracted: dict[str, Any] = {}
    needs_date: bool = False
    needs_bus: bool = False
    sugerencia_categoria: str | None = None
    notas_ocr: str | None = None
    # Si el OCR falló pero igual guardamos el archivo, va un warning acá.
    warning: str | None = None
    # Dedupe exacto por hash (no se creó nada salvo que force=true).
    duplicate_of: InvoiceRead | None = None
    # Dedupe semántico por RUC+serie+número (aviso, la factura sí se creó).
    possible_duplicates: list[InvoiceRead] = []


class InvoiceMoveResult(InvoiceUploadResult):
    """Respuesta de POST /api/invoices/from-document/{document_id} (mover un
    Documento a Facturas). Es la misma respuesta del upload + el id del
    documento de origen.

    Si el archivo ya estaba archivado en Facturas (mismo hash) y no se forzó,
    `invoice` viene null, `duplicate_of` trae la existente y el documento NO
    se borra (el cliente pregunta si quitarlo de Documentos)."""

    source_document_id: int


class InvoiceAttachResult(BaseModel):
    """Resultado de adjuntar una factura a un gasto/ingreso existente (calendario).

    Si el archivo es idéntico (hash) a una factura ya guardada y no se forzó,
    `invoice` viene null y `duplicate_of` trae la existente para avisar."""

    invoice: InvoiceRead | None = None
    duplicate_of: InvoiceRead | None = None


class InvoiceUpdate(BaseModel):
    """Edición manual de campos de la factura (módulo Facturas / preview editable).

    Solo se aplican los campos presentes (exclude_unset)."""

    kind: InvoiceKind | None = None
    emisor_razon_social: str | None = None
    emisor_ruc: str | None = Field(None, max_length=11)
    serie: str | None = Field(None, max_length=10)
    numero: str | None = Field(None, max_length=20)
    fecha_factura: date | None = None
    monto_total: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    moneda: str | None = Field(None, max_length=3)
    descripcion: str | None = None
    bus_id: int | None = None
    notes: str | None = None
    # "Guardar datos de la factura" manda guardada=True para archivar el borrador.
    guardada: bool | None = None


class ExpenseBusShareInput(BaseModel):
    """Parte de un bus en un gasto compartido (reparto)."""

    bus_id: int
    monto_parte: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)


class RegisterAsExpenseRequest(BaseModel):
    """Datos para crear el Expense vinculado a una factura.

    Todos opcionales: si se omiten, se usan los datos extraídos de la factura.

    Para gastos compartidos: `scope` = varios_buses / todos_los_buses y `buses`
    con el reparto (la suma de las partes debe dar el monto)."""

    bus_id: int | None = None
    fecha: date | None = None
    descripcion: str | None = Field(None, min_length=1)
    monto: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2)
    categoria: ExpenseCategory | None = None
    scope: ExpenseScope | None = None
    buses: list[ExpenseBusShareInput] | None = None


class RegisterAsIncomeRequest(BaseModel):
    """Datos para crear el ExtraIncome vinculado a una factura.

    `bus_id` es obligatorio (los ingresos extra siempre pertenecen a un bus)."""

    bus_id: int
    fecha: date | None = None
    descripcion: str | None = Field(None, min_length=1)
    monto: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2)

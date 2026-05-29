"""Modelo `Invoice` — comprobantes (facturas, boletas, notas de venta, etc.)
que el usuario sube al sistema, ya sea como gastos o como ingresos.

Fase 6: OCR de facturas con GPT-4o Vision.

Cada Invoice tiene:
  - El archivo original (imagen/PDF/XML) en disco persistente (no expira)
  - Datos extraídos por la IA o parser (emisor, RUC, serie, número, monto, fecha)
  - El tipo identificado (gasto | ingreso | indeterminado)
  - Opcionalmente vinculado a un Expense o ExtraIncome si el user lo registró
  - JSON raw con todo lo que devolvió el OCR (para auditoría / re-procesamiento)

Filosofía:
  - La factura es un OBJETO INDEPENDIENTE del gasto/ingreso. El user puede
    subir una factura y NO registrarla como gasto (solo guardarla para
    archivo legal/SUNAT). O viceversa, registrar un gasto manualmente sin
    factura asociada.
  - Si la registra como gasto/ingreso, se vincula vía FK opcionales.
"""
from __future__ import annotations

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.bus import Bus
    from bovapp.models.expense import Expense
    from bovapp.models.extra_income import ExtraIncome


class InvoiceKind(str, enum.Enum):
    """Tipo de comprobante a nivel comercial — ¿es algo que cobramos o pagamos?"""

    GASTO = "gasto"           # Compra (gastamos plata): combustible, llantas, etc.
    INGRESO = "ingreso"       # Venta (ingresamos plata): factura emitida por nosotros
    INDETERMINADO = "indeterminado"  # OCR no pudo determinar — el user debe decidir


class InvoiceFileKind(str, enum.Enum):
    """Tipo del archivo subido (orienta el procesamiento)."""

    IMAGE = "image"   # JPG, PNG, HEIC, WebP — requiere Vision
    PDF = "pdf"       # PDF (escaneado o vectorial) — mix de PyMuPDF + Vision si hace falta
    XML = "xml"       # XML SUNAT — parser estructurado, sin Vision


class Invoice(Base, TimestampMixin):
    """Comprobante subido por el usuario.

    El archivo original se guarda en /app/data/invoices/{user_id}/{id}.{ext}
    y NO expira. Es la fuente de verdad para auditorías o disputas con SUNAT.
    """

    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    # ─────────── Archivo ───────────
    # Path relativo a /app/data/invoices/ (ej. "{user_id}/123.jpg")
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    file_mime: Mapped[str] = mapped_column(String(80), nullable=False)
    file_kind: Mapped[InvoiceFileKind] = mapped_column(
        Enum(InvoiceFileKind, name="invoice_file_kind"),
        nullable=False,
    )
    file_size_bytes: Mapped[int] = mapped_column(nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    # Hash SHA-256 (hex) de los bytes del archivo — para detectar el re-subir
    # del MISMO archivo (dedupe exacto). Nullable por compat con filas previas.
    file_sha256: Mapped[str | None] = mapped_column(String(64), index=True)

    # ─────────── Identificación comercial ───────────
    kind: Mapped[InvoiceKind] = mapped_column(
        Enum(InvoiceKind, name="invoice_kind"),
        nullable=False,
        default=InvoiceKind.INDETERMINADO,
    )

    # Datos del emisor (quien emitió la factura)
    emisor_razon_social: Mapped[str | None] = mapped_column(String(255))
    emisor_ruc: Mapped[str | None] = mapped_column(String(11), index=True)

    # Identificación del comprobante (SUNAT-style: F001-00123)
    serie: Mapped[str | None] = mapped_column(String(10))
    numero: Mapped[str | None] = mapped_column(String(20))

    # ─────────── Fechas ───────────
    # Fecha que figura EN la factura. Puede ser null si el OCR no la pudo
    # extraer o si el comprobante no la trae (raro pero posible).
    fecha_factura: Mapped[date | None] = mapped_column(Date, index=True)
    # Fecha en que se subió al sistema. Siempre presente.
    fecha_subida: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # ─────────── Montos ───────────
    monto_total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    moneda: Mapped[str] = mapped_column(String(3), default="PEN", nullable=False)

    # ─────────── Contenido ───────────
    descripcion: Mapped[str | None] = mapped_column(Text)
    # JSON con TODO lo que devolvió el OCR/parser. Para audit y re-process.
    raw_extracted: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Confianza promedio reportada por Vision (0..1). Null si no aplica (XML).
    confidence_score: Mapped[float | None] = mapped_column(Float)

    # ─────────── Vínculos opcionales ───────────
    # Si el user registró este comprobante como Expense o ExtraIncome, queda
    # vinculado. Si no (solo lo subió como archivo), los dos campos son null.
    bus_id: Mapped[int | None] = mapped_column(
        ForeignKey("buses.id", ondelete="SET NULL"), index=True
    )
    expense_id: Mapped[int | None] = mapped_column(
        ForeignKey("expenses.id", ondelete="SET NULL"), index=True
    )
    extra_income_id: Mapped[int | None] = mapped_column(
        ForeignKey("extra_incomes.id", ondelete="SET NULL"), index=True
    )

    # Notas adicionales del usuario
    notes: Mapped[str | None] = mapped_column(Text)

    # ─────────── Estado ───────────
    # Borrador (False) vs archivada (True). Al subir nace como borrador: el OCR
    # corre y se muestra el preview, pero NO aparece en el listado hasta que el
    # usuario la guarda explícitamente o registra el gasto/ingreso (ambos la
    # archivan). Los borradores abandonados se descartan al cerrar el preview.
    guardada: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )

    # ─────────── Relations ───────────
    bus: Mapped["Bus | None"] = relationship()
    expense: Mapped["Expense | None"] = relationship(foreign_keys=[expense_id])
    extra_income: Mapped["ExtraIncome | None"] = relationship(foreign_keys=[extra_income_id])

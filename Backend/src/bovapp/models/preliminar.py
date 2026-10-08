"""Preliminares de factura: datos del emisor, clientes y el historial.

Una preliminar es la pre-factura que se le manda al cliente para que la
apruebe antes de emitir la factura electrónica en SUNAT. El cálculo y el PDF
los hace el núcleo puro `bovapp.services.preliminares`; estas tablas solo
guardan lo que BovApp necesita para no reescribir datos y poder re-descargar:

- `facturacion_emisor` (1:1 con el usuario): lo que le falta al perfil del
  negocio para facturar (departamento, urbanización, establecimiento y la
  cuenta de detracciones del Banco de la Nación). La razón social, el RUC,
  la dirección, la provincia y el distrito (`ciudad`) siguen en
  `business_profiles`.
- `facturacion_clientes`: clientes de facturación guardados por usuario (RUC
  único por usuario), con su plazo de pago (`dias_credito`: NULL = el mismo
  día del mes siguiente a la emisión) y su detracción por defecto.
- `preliminares_factura`: historial con correlativo por usuario, la entrada
  completa (JSON) que generó el PDF y los totales para listarlas sin
  recalcular. El PDF no se guarda: se vuelve a dibujar desde la entrada, que
  da siempre el mismo resultado.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from bovapp.models.base import Base, TimestampMixin

# Valores válidos de `detraccion` en los clientes (texto, no enum de Postgres).
DETRACCION_MODOS = ("auto", "si", "no")
# Origen de cada preliminar del historial.
PRELIMINAR_ORIGENES = ("manual", "calendario", "sia")


class FacturacionEmisor(Base, TimestampMixin):
    """Datos de facturación del emisor que no están en `business_profiles`."""

    __tablename__ = "facturacion_emisor"
    __table_args__ = (UniqueConstraint("user_id", name="uq_facturacion_emisor_user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    departamento: Mapped[str | None] = mapped_column(String(80))
    urbanizacion: Mapped[str | None] = mapped_column(String(120))
    # Texto completo del establecimiento, si difiere del que se arma con la
    # dirección fiscal.
    establecimiento: Mapped[str | None] = mapped_column(Text)
    cuenta_detracciones: Mapped[str | None] = mapped_column(String(30))


class ClienteFacturacion(Base, TimestampMixin):
    """Cliente al que se le emiten preliminares (y luego facturas)."""

    __tablename__ = "facturacion_clientes"
    __table_args__ = (UniqueConstraint("user_id", "ruc", name="uq_facturacion_clientes_user_ruc"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    ruc: Mapped[str] = mapped_column(String(11), nullable=False)
    razon_social: Mapped[str] = mapped_column(String(200), nullable=False)
    direccion: Mapped[str] = mapped_column(Text, nullable=False)
    # Plazo de la cuota única: NULL (por defecto) = vence el mismo día del mes
    # siguiente a la emisión (31/08 -> 30/09); un número = esos días después de
    # la emisión (p. ej. +10 o +7 para clientes que pagan así).
    dias_credito: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Plazo propio de los VIAJES INTERNOS si el cliente los paga con otro plazo
    # que los principales; null = el mismo `dias_credito`.
    dias_credito_internos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Detracción por defecto del cliente: "auto" (solo si el total supera
    # S/ 700), "si" (siempre) o "no" (nunca).
    detraccion: Mapped[str] = mapped_column(
        String(4), nullable=False, default="auto", server_default="auto"
    )


class PreliminarFactura(Base):
    """Una preliminar generada (historial para listar y re-descargar)."""

    __tablename__ = "preliminares_factura"
    __table_args__ = (
        UniqueConstraint("user_id", "numero", name="uq_preliminares_factura_user_numero"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # Correlativo interno por usuario (P-0001): se imprime solo en el formato
    # factura_sunat; en preliminar_sunat va en los metadatos y en el nombre del archivo.
    numero: Mapped[int] = mapped_column(Integer, nullable=False)
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("facturacion_clientes.id", ondelete="SET NULL"), index=True
    )
    # Copia del cliente al momento de generarla (el cliente puede cambiar o borrarse).
    cliente_ruc: Mapped[str] = mapped_column(String(11), nullable=False)
    cliente_razon_social: Mapped[str] = mapped_column(String(200), nullable=False)
    fecha_emision: Mapped[date] = mapped_column(Date, nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    valor_venta: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    igv: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    importe_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    detraccion_monto: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    neto_pendiente: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # `PreliminarEntrada` completa en JSON (con el número ya asignado).
    entrada: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    origen: Mapped[str] = mapped_column(
        String(20), nullable=False, default="manual", server_default="manual"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

"""add preliminares de factura (emisor, clientes e historial)

Revision ID: b6d4f2a8c913
Revises: a7f1c3e9d520
Create Date: 2026-10-07 12:00:00.000000

Generador de preliminares de factura (pre-facturas que el cliente aprueba
antes de emitir la factura electrónica en SUNAT). Migración aditiva: solo
crea tablas nuevas, no toca las existentes.

  - `facturacion_emisor`: datos del emisor que faltan en `business_profiles`
    (departamento, urbanización, establecimiento y cuenta de detracciones).
  - `facturacion_clientes`: clientes guardados por usuario (RUC único por
    usuario), con su plazo de pago (`dias_credito`: NULL = el mismo día del
    mes siguiente a la emisión; un número = esos días), opcionalmente otro
    plazo para los viajes internos, y su detracción por defecto
    (auto | si | no).
  - `preliminares_factura`: historial con correlativo por usuario y la
    entrada completa en JSON para volver a dibujar el PDF.

Sin enums de PostgreSQL: los modos (`auto`/`si`/`no`) y el origen se guardan
como texto, así no hace falta `ALTER TYPE` para agregar valores en el futuro.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b6d4f2a8c913"
down_revision: str | None = "a7f1c3e9d520"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "facturacion_emisor",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("departamento", sa.String(length=80), nullable=True),
        sa.Column("urbanizacion", sa.String(length=120), nullable=True),
        sa.Column("establecimiento", sa.Text(), nullable=True),
        sa.Column("cuenta_detracciones", sa.String(length=30), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("user_id", name="uq_facturacion_emisor_user_id"),
    )

    op.create_table(
        "facturacion_clientes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ruc", sa.String(length=11), nullable=False),
        sa.Column("razon_social", sa.String(length=200), nullable=False),
        sa.Column("direccion", sa.Text(), nullable=False),
        sa.Column("dias_credito", sa.Integer(), nullable=True),
        sa.Column("dias_credito_internos", sa.Integer(), nullable=True),
        sa.Column("detraccion", sa.String(length=4), server_default="auto", nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("user_id", "ruc", name="uq_facturacion_clientes_user_ruc"),
    )
    op.create_index(
        "ix_facturacion_clientes_user_id", "facturacion_clientes", ["user_id"]
    )

    op.create_table(
        "preliminares_factura",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column(
            "cliente_id",
            sa.Integer(),
            sa.ForeignKey("facturacion_clientes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("cliente_ruc", sa.String(length=11), nullable=False),
        sa.Column("cliente_razon_social", sa.String(length=200), nullable=False),
        sa.Column("fecha_emision", sa.Date(), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("valor_venta", sa.Numeric(12, 2), nullable=False),
        sa.Column("igv", sa.Numeric(12, 2), nullable=False),
        sa.Column("importe_total", sa.Numeric(12, 2), nullable=False),
        sa.Column("detraccion_monto", sa.Numeric(12, 2), nullable=True),
        sa.Column("neto_pendiente", sa.Numeric(12, 2), nullable=False),
        sa.Column("entrada", sa.JSON(), nullable=False),
        sa.Column("origen", sa.String(length=20), server_default="manual", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("user_id", "numero", name="uq_preliminares_factura_user_numero"),
    )
    op.create_index(
        "ix_preliminares_factura_user_id", "preliminares_factura", ["user_id"]
    )
    op.create_index(
        "ix_preliminares_factura_cliente_id", "preliminares_factura", ["cliente_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_preliminares_factura_cliente_id", "preliminares_factura")
    op.drop_index("ix_preliminares_factura_user_id", "preliminares_factura")
    op.drop_table("preliminares_factura")
    op.drop_index("ix_facturacion_clientes_user_id", "facturacion_clientes")
    op.drop_table("facturacion_clientes")
    op.drop_table("facturacion_emisor")

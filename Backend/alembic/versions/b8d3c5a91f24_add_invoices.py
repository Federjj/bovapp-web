"""add invoices table (Fase 6 — OCR de facturas)

Revision ID: b8d3c5a91f24
Revises: a3c8e1d6f209
Create Date: 2026-05-27 14:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b8d3c5a91f24"
down_revision: str | None = "a3c8e1d6f209"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Enums. IMPORTANTE: las etiquetas del tipo Postgres deben ser los NOMBRES
    # de los miembros del enum Python (GASTO, IMAGE, ...), NO sus .value. Esa es
    # la convención del resto del proyecto (expense_category, message_role) y lo
    # que SQLAlchemy envía por default para columnas `Enum(MiEnum)`.
    #
    # Usamos create_type=False para que `op.create_table` NO intente re-crear los
    # tipos (los creamos explícitamente acá con checkfirst=True). Sin esto,
    # create_table emite un CREATE TYPE implícito por cada columna Enum y choca
    # con el que ya creamos ("type already exists").
    invoice_kind = postgresql.ENUM(
        "GASTO", "INGRESO", "INDETERMINADO",
        name="invoice_kind",
        create_type=False,
    )
    invoice_file_kind = postgresql.ENUM(
        "IMAGE", "PDF", "XML",
        name="invoice_file_kind",
        create_type=False,
    )
    invoice_kind.create(op.get_bind(), checkfirst=True)
    invoice_file_kind.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "invoices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        # File
        sa.Column("file_path", sa.String(length=255), nullable=False),
        sa.Column("file_mime", sa.String(length=80), nullable=False),
        sa.Column("file_kind", invoice_file_kind, nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        # Identificación
        sa.Column(
            "kind",
            invoice_kind,
            nullable=False,
            server_default=sa.text("'INDETERMINADO'"),
        ),
        sa.Column("emisor_razon_social", sa.String(length=255), nullable=True),
        sa.Column("emisor_ruc", sa.String(length=11), nullable=True),
        sa.Column("serie", sa.String(length=10), nullable=True),
        sa.Column("numero", sa.String(length=20), nullable=True),
        # Fechas
        sa.Column("fecha_factura", sa.Date(), nullable=True),
        sa.Column(
            "fecha_subida",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        # Montos
        sa.Column("monto_total", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column(
            "moneda", sa.String(length=3), nullable=False, server_default=sa.text("'PEN'")
        ),
        # Contenido
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column("raw_extracted", sa.JSON(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        # Vínculos
        sa.Column("bus_id", sa.Integer(), nullable=True),
        sa.Column("expense_id", sa.Integer(), nullable=True),
        sa.Column("extra_income_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        # Timestamps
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["bus_id"], ["buses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["extra_income_id"], ["extra_incomes.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # Índices
    op.create_index("ix_invoices_user_id", "invoices", ["user_id"])
    op.create_index("ix_invoices_emisor_ruc", "invoices", ["emisor_ruc"])
    op.create_index("ix_invoices_fecha_factura", "invoices", ["fecha_factura"])
    op.create_index("ix_invoices_fecha_subida", "invoices", ["fecha_subida"])
    op.create_index("ix_invoices_bus_id", "invoices", ["bus_id"])
    op.create_index("ix_invoices_expense_id", "invoices", ["expense_id"])
    op.create_index("ix_invoices_extra_income_id", "invoices", ["extra_income_id"])


def downgrade() -> None:
    op.drop_index("ix_invoices_extra_income_id", table_name="invoices")
    op.drop_index("ix_invoices_expense_id", table_name="invoices")
    op.drop_index("ix_invoices_bus_id", table_name="invoices")
    op.drop_index("ix_invoices_fecha_subida", table_name="invoices")
    op.drop_index("ix_invoices_fecha_factura", table_name="invoices")
    op.drop_index("ix_invoices_emisor_ruc", table_name="invoices")
    op.drop_index("ix_invoices_user_id", table_name="invoices")
    op.drop_table("invoices")
    sa.Enum(name="invoice_file_kind").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="invoice_kind").drop(op.get_bind(), checkfirst=True)

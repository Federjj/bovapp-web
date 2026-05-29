"""add guardada (borrador vs archivada) a invoices

Revision ID: d7f2b9c4e310
Revises: c5e1a9f3d7b2
Create Date: 2026-05-28 19:25:00.000000

Las facturas nacen como BORRADOR (guardada=False) al subirse: el OCR corre y se
muestra el preview, pero NO aparecen en el listado hasta que el usuario aprieta
"Guardar datos de la factura" o registra el gasto/ingreso (ambos la archivan).

Las filas previas (creadas con el modelo viejo de guardar-al-subir) se marcan
como guardada=True para no desaparecer del módulo.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d7f2b9c4e310"
down_revision: str | None = "c5e1a9f3d7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # server_default true → backfill de filas existentes como archivadas.
    op.add_column(
        "invoices",
        sa.Column(
            "guardada", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
    )
    # Para filas NUEVAS el default del lado DB pasa a false (borrador). El app
    # igual setea guardada explícitamente, esto es solo una red de seguridad.
    op.alter_column("invoices", "guardada", server_default=sa.text("false"))
    op.create_index("ix_invoices_guardada", "invoices", ["guardada"])


def downgrade() -> None:
    op.drop_index("ix_invoices_guardada", table_name="invoices")
    op.drop_column("invoices", "guardada")

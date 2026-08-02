"""add driver salary: adelanto_sueldo category + bus salary rates

Revision ID: e5b1c8d2a7f3
Revises: d4a6f8b1c209
Create Date: 2026-08-02 10:00:00.000000

Fase sueldos del chofer:
  1. Nuevo valor de enum `expense_category`: 'adelanto_sueldo'. Separa el
     adelanto AL CHOFER de otros gastos de sueldo (contador, etc.) para
     que la liquidación semanal reste solo lo correcto.
  2. Columnas `sueldo_diario` y `monto_por_viaje` en `buses`: la tarifa
     del chofer de cada bus (nullable → el cálculo cae a un default si no
     se fijó). Sin historial de vigencia (decisión: pago semanal ya
     liquidado no se recalcula en la práctica).

NOTA enum: SQLAlchemy guarda las categorías por el NOMBRE del miembro del
enum (mayúsculas), no por su value. El enum original se creó con
'LLANTAS','COMBUSTIBLE',… (ver 885ae501be66). Por eso agregamos
'ADELANTO_SUELDO' (mayúsculas), NO 'adelanto_sueldo'.

`ALTER TYPE ... ADD VALUE` corre bien dentro de la transacción de Alembic
en Postgres 12+. No usamos el valor nuevo en esta misma migración (solo
agregamos columnas), así que no hay conflicto.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5b1c8d2a7f3"
down_revision: str | None = "d4a6f8b1c209"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ADD VALUE fuera de la transacción (autocommit_block) — forma robusta.
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TYPE expense_category ADD VALUE IF NOT EXISTS 'ADELANTO_SUELDO'"
        )
    op.add_column(
        "buses", sa.Column("sueldo_diario", sa.Numeric(10, 2), nullable=True)
    )
    op.add_column(
        "buses", sa.Column("monto_por_viaje", sa.Numeric(10, 2), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("buses", "monto_por_viaje")
    op.drop_column("buses", "sueldo_diario")
    # El valor de enum 'adelanto_sueldo' NO se elimina: Postgres no soporta
    # DROP VALUE en un enum de forma simple, y dejarlo es inocuo.

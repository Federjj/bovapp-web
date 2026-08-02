"""fix adelanto_sueldo enum: usar el NOMBRE en mayúsculas

Revision ID: f6c2d9e3b8a4
Revises: e5b1c8d2a7f3
Create Date: 2026-08-02 12:00:00.000000

La migración e5b1c8d2a7f3 agregó por error el valor en minúsculas
('adelanto_sueldo'), pero SQLAlchemy guarda las categorías por el NOMBRE
del miembro del enum (mayúsculas: 'COMBUSTIBLE', 'SUELDO', …). Por eso las
queries fallaban con:
    invalid input value for enum expense_category: "ADELANTO_SUELDO"

Acá agregamos el valor correcto 'ADELANTO_SUELDO'. En BDs nuevas (donde
e5b1c8d2a7f3 ya se corrigió a mayúsculas) el IF NOT EXISTS lo hace no-op.
El 'adelanto_sueldo' minúscula sobrante queda inocuo (Postgres no soporta
DROP VALUE simple y nadie lo usa).
"""
from collections.abc import Sequence

from alembic import op

revision: str = "f6c2d9e3b8a4"
down_revision: str | None = "e5b1c8d2a7f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # `ALTER TYPE ... ADD VALUE` es frágil dentro de la transacción de
    # Alembic (según versión de PG, el valor puede no persistir/verse).
    # `autocommit_block()` lo saca de la transacción → forma canónica y
    # robusta para agregar valores de enum.
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TYPE expense_category ADD VALUE IF NOT EXISTS 'ADELANTO_SUELDO'"
        )


def downgrade() -> None:
    # No se puede quitar un valor de enum en Postgres de forma simple; queda.
    pass

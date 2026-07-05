"""add bus color

Revision ID: c3d5e7f9a2b4
Revises: b2c4d6e8f1a3
Create Date: 2026-07-04 18:45:00.000000

Agrega columna `color` VARCHAR(7) opcional a la tabla `buses` para
identificación visual (calendar, dashboard, filtros, etc).

Backfill de buses existentes: asignar color de la paleta de 8 según
orden de creación DENTRO de cada user (rojo, naranja, amarillo, verde,
cyan, azul, morado, rosa). El módulo 8 aplica cuando el user tiene
más de 8 buses (raro pero posible).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3d5e7f9a2b4"
down_revision: str | None = "b2c4d6e8f1a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Paleta Tailwind 500 — 8 colores vibrantes y distinguibles.
_PALETTE = [
    "#EF4444",  # rojo
    "#F97316",  # naranja
    "#EAB308",  # amarillo
    "#22C55E",  # verde
    "#06B6D4",  # cyan
    "#3B82F6",  # azul
    "#A855F7",  # morado
    "#EC4899",  # rosa
]


def upgrade() -> None:
    op.add_column(
        "buses", sa.Column("color", sa.String(length=7), nullable=True)
    )

    # Backfill: asignar color según ROW_NUMBER particionado por user_id.
    # El "-1" es porque ROW_NUMBER arranca en 1 y la paleta en índice 0.
    when_clauses = "\n".join(
        f"                WHEN {i} THEN '{color}'"
        for i, color in enumerate(_PALETTE)
    )
    op.execute(
        f"""
        WITH numbered AS (
            SELECT
                id,
                ((ROW_NUMBER() OVER (
                    PARTITION BY user_id ORDER BY id
                ) - 1) % {len(_PALETTE)}) AS palette_idx
            FROM buses
        )
        UPDATE buses
        SET color = CASE numbered.palette_idx
{when_clauses}
            END
        FROM numbered
        WHERE buses.id = numbered.id;
        """
    )


def downgrade() -> None:
    op.drop_column("buses", "color")

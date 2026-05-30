"""add expense scope + expense_buses (gastos compartidos / extracurriculares)

Revision ID: e1a2b3c4d5f6
Revises: d7f2b9c4e310
Create Date: 2026-05-29 12:00:00.000000

Fase 9.1. Agrega:
  - enum `expense_scope` (UN_BUS / VARIOS_BUSES / TODOS_LOS_BUSES / EXTRACURRICULAR)
  - columna `expenses.scope`
  - tabla `expense_buses(expense_id, bus_id, monto_parte)` para repartir gastos
    compartidos entre buses.

Backfill de filas existentes:
  - bus_id NOT NULL → UN_BUS
  - bus_id NULL     → EXTRACURRICULAR (los "gastos generales" de antes)
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e1a2b3c4d5f6"
down_revision: str | None = "d7f2b9c4e310"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Enum con etiquetas = NOMBRES del enum Python (convención del proyecto).
    expense_scope = postgresql.ENUM(
        "UN_BUS",
        "VARIOS_BUSES",
        "TODOS_LOS_BUSES",
        "EXTRACURRICULAR",
        name="expense_scope",
        create_type=False,
    )
    expense_scope.create(op.get_bind(), checkfirst=True)

    # Columna con server_default UN_BUS → backfillea todo a UN_BUS primero.
    op.add_column(
        "expenses",
        sa.Column(
            "scope", expense_scope, nullable=False, server_default=sa.text("'UN_BUS'")
        ),
    )
    # Los gastos sin bus pasan a EXTRACURRICULAR.
    op.execute("UPDATE expenses SET scope = 'EXTRACURRICULAR' WHERE bus_id IS NULL")

    # Tabla puente para repartos de gastos compartidos.
    op.create_table(
        "expense_buses",
        sa.Column("expense_id", sa.Integer(), nullable=False),
        sa.Column("bus_id", sa.Integer(), nullable=False),
        sa.Column("monto_parte", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["bus_id"], ["buses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("expense_id", "bus_id"),
    )
    op.create_index("ix_expense_buses_bus_id", "expense_buses", ["bus_id"])


def downgrade() -> None:
    op.drop_index("ix_expense_buses_bus_id", table_name="expense_buses")
    op.drop_table("expense_buses")
    op.drop_column("expenses", "scope")
    sa.Enum(name="expense_scope").drop(op.get_bind(), checkfirst=True)

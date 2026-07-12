"""add monthly rates

Revision ID: d4a6f8b1c209
Revises: c3d5e7f9a2b4
Create Date: 2026-07-12 20:30:00.000000

Nueva tabla `monthly_rates` para almacenar la "tarifa oficial del mes"
que fija el user por (bus, año, mes). Reemplaza la lógica derivada
"tarifa vigente al fin del mes" del Excel report.

Backfill: por cada (bus, año, mes) que tenga al menos un DailyRecord,
crear una entrada en `monthly_rates` con el valor de la tarifa vigente
al último día de ese mes. Así el user abre el sistema y ya ve valores
sensatos pre-poblados; puede editarlos manualmente si no coinciden con
lo que él considera la tarifa del mes.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4a6f8b1c209"
down_revision: str | None = "c3d5e7f9a2b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "monthly_rates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "bus_id",
            sa.Integer(),
            sa.ForeignKey("buses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("valor", sa.Numeric(10, 2), nullable=False),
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
        sa.UniqueConstraint(
            "bus_id", "year", "month", name="uq_monthly_rate_bus_year_month",
        ),
    )
    op.create_index(
        "ix_monthly_rates_user_id", "monthly_rates", ["user_id"],
    )
    op.create_index(
        "ix_monthly_rates_bus_id", "monthly_rates", ["bus_id"],
    )

    # ── Backfill ──
    # Para cada (bus, año, mes) donde exista al menos un DailyRecord,
    # crear MonthlyRate = valor de la tarifa vigente al último día del
    # mes. Si no hay tarifa vigente ese día, buscamos hacia atrás dentro
    # del mismo mes; si tampoco hay, skipeamos ese (bus, mes) — el user
    # lo va a completar manualmente cuando abra el calendario.
    #
    # Uso `LATERAL` para la búsqueda de la tarifa vigente al fin del
    # mes; después caemos a la primera del mes como fallback. Todo en
    # un solo INSERT ... SELECT.
    op.execute(
        """
        WITH bus_months AS (
            SELECT DISTINCT
                dr.user_id,
                dr.bus_id,
                EXTRACT(YEAR FROM dr.fecha)::int AS year,
                EXTRACT(MONTH FROM dr.fecha)::int AS month
            FROM daily_records dr
        ),
        bus_month_ends AS (
            SELECT
                bm.user_id,
                bm.bus_id,
                bm.year,
                bm.month,
                (make_date(bm.year, bm.month, 1)
                  + INTERVAL '1 month'
                  - INTERVAL '1 day')::date AS end_of_month,
                make_date(bm.year, bm.month, 1) AS start_of_month
            FROM bus_months bm
        )
        INSERT INTO monthly_rates (user_id, bus_id, year, month, valor)
        SELECT
            bme.user_id,
            bme.bus_id,
            bme.year,
            bme.month,
            COALESCE(
                (
                    SELECT t.valor
                    FROM tarifas t
                    WHERE t.bus_id = bme.bus_id
                      AND t.fecha_inicio <= bme.end_of_month
                      AND (t.fecha_fin IS NULL OR t.fecha_fin >= bme.end_of_month)
                    ORDER BY t.fecha_inicio DESC
                    LIMIT 1
                ),
                (
                    SELECT t.valor
                    FROM tarifas t
                    WHERE t.bus_id = bme.bus_id
                      AND t.fecha_inicio <= bme.end_of_month
                      AND (t.fecha_fin IS NULL OR t.fecha_fin >= bme.start_of_month)
                    ORDER BY t.fecha_inicio DESC
                    LIMIT 1
                )
            ) AS valor
        FROM bus_month_ends bme
        WHERE EXISTS (
            SELECT 1 FROM tarifas t
            WHERE t.bus_id = bme.bus_id
              AND t.fecha_inicio <= bme.end_of_month
              AND (t.fecha_fin IS NULL OR t.fecha_fin >= bme.start_of_month)
        );
        """
    )


def downgrade() -> None:
    op.drop_index("ix_monthly_rates_bus_id", table_name="monthly_rates")
    op.drop_index("ix_monthly_rates_user_id", table_name="monthly_rates")
    op.drop_table("monthly_rates")

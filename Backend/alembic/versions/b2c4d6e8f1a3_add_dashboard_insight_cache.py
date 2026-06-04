"""add dashboard_insight_cache table (Fase 14.A)

Revision ID: b2c4d6e8f1a3
Revises: a1c2e4f6b8d0
Create Date: 2026-06-05 00:00:00.000000

Cache persistente para los análisis con LLM del dashboard. Antes cada
reload disparaba 3 llamadas al LLM (monthly_analysis, forecast,
recommendations) — caro y sin valor para el usuario porque el resultado
sobre los mismos datos es idéntico.

Tabla `dashboard_insight_cache` con unique key compuesta:
  (user_id, insight_kind, params_hash)

El `params_hash` es un sha256 hex (64 chars) del JSON canonical de los
parámetros de entrada — así requests equivalentes hashean igual.

Sin TTL automático: el cache vive hasta que el usuario clickee
"refrescar" (endpoint con `?force=true` que regenera y reemplaza).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b2c4d6e8f1a3"
down_revision: str | None = "a1c2e4f6b8d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dashboard_insight_cache",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("insight_kind", sa.String(length=32), nullable=False),
        sa.Column("params_hash", sa.String(length=64), nullable=False),
        sa.Column("markdown", sa.Text(), nullable=False),
        sa.Column(
            "snapshot_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("period_desde", sa.DateTime(), nullable=True),
        sa.Column("period_hasta", sa.DateTime(), nullable=True),
        sa.Column(
            "generated_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "user_id",
            "insight_kind",
            "params_hash",
            name="uq_dashboard_insight_cache_key",
        ),
    )

    # Índice para el lookup más común (existencia por user + kind + hash).
    op.create_index(
        "ix_dashboard_insight_cache_lookup",
        "dashboard_insight_cache",
        ["user_id", "insight_kind", "params_hash"],
    )

    # Index secundario para FK + scans by user (limpieza, etc.)
    op.create_index(
        "ix_dashboard_insight_cache_user_id",
        "dashboard_insight_cache",
        ["user_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_dashboard_insight_cache_user_id", "dashboard_insight_cache")
    op.drop_index("ix_dashboard_insight_cache_lookup", "dashboard_insight_cache")
    op.drop_table("dashboard_insight_cache")

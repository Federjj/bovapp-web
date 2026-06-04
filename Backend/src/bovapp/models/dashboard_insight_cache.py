"""DashboardInsightCache (Fase 14.A).

Cache server-side persistente para los análisis con LLM del dashboard
(`monthly_analysis`, `forecast`, `recommendations`).

PROBLEMA:
  Antes del cache, cada reload de la página y cada cambio de filtros
  disparaba 3 llamadas al LLM. Eso quema tokens muy rápido sin valor
  para el usuario (el análisis sobre los mismos datos da el mismo
  resultado).

DECISIONES CLAVE:
  - Cache por `(user_id, insight_kind, params_hash)`.
    El `params_hash` es un hex sha256 corto del JSON canonicalizado de
    los parámetros de entrada — así dos requests con los mismos filtros
    comparten cache.
  - NO hay TTL automático. El cache vive hasta que:
      a) El usuario clickea "refrescar" en el card → endpoint con
         `?force=true` → se regenera y reemplaza el cache.
      b) Algún día decidamos invalidar al cambiar datos relacionados
         (futuro: invalidar el cache mensual cuando se registra un
         gasto en ese mes). Por ahora KISS: el refresh manual basta.
  - Guardamos `markdown` + `snapshot_json` para que el cache sea
    self-contained y pueda hacer surface "Generado el X" en el frontend.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from bovapp.models.base import Base


class DashboardInsightCache(Base):
    """Una entrada de cache por (user, insight_kind, params_hash).

    Si la fila existe → devolver `markdown` directamente, sin llamar al LLM.
    Si no existe → llamar al LLM, persistir, devolver.
    Si `force=true` → upsert (regenerar y reemplazar)."""

    __tablename__ = "dashboard_insight_cache"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # "monthly_analysis" | "forecast" | "recommendations"
    insight_kind: Mapped[str] = mapped_column(String(32), nullable=False)

    # sha256 hex (64 chars) del JSON canonical de los params de entrada
    # (ej. {"year":2026,"month":5} para monthly, {"desde":"...","hasta":"..."} para recos)
    params_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # Output del LLM (markdown que el frontend renderiza).
    markdown: Mapped[str] = mapped_column(Text, nullable=False)

    # Snapshot de datos que se le pasó al LLM (para debugging + posible re-render).
    # JSONB para que Postgres lo indexe natively.
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    # Rango del período al que se refiere el insight (informativo, puede ser null).
    period_desde: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    period_hasta: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Timestamp de generación. Se actualiza al regenerar (force=true).
    generated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "insight_kind", "params_hash",
            name="uq_dashboard_insight_cache_key",
        ),
        Index(
            "ix_dashboard_insight_cache_lookup",
            "user_id", "insight_kind", "params_hash",
        ),
    )

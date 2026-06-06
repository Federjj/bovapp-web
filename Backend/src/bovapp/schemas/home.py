"""Schemas para el endpoint del HomeScreen de la app móvil (Fase B4.A).

Diseño:
  - **Un solo endpoint** (`GET /api/home/snapshot`) que devuelve todo lo que
    la pantalla home necesita en una sola request. Optimiza para mobile:
    menos latencia, menos data, un único estado de loading.
  - El cliente NO calcula nada — el backend ya manda el estado del día
    resuelto ("worked"/"not_worked"/"no_record"), el monto de la tarifa
    vigente y los items de actividad ordenados por fecha desc.
  - El `time_label` ("hace 12 min", "ayer 18:40") lo computa el cliente a
    partir de `occurred_at` ISO 8601 para evitar problemas de TZ.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

# Tipos discriminados — el cliente Android los matchea en un `when` exhaustivo.
BusTodayStatus = Literal["worked", "not_worked", "no_record"]
ActivityKind = Literal["expense", "income", "day_worked", "day_not_worked"]


class BusTodayDto(BaseModel):
    """Estado de UN bus para el día actual."""

    bus_id: int
    alias: str
    placa: str
    status: BusTodayStatus
    # null si status != "worked" o si no hay tarifa vigente.
    tarifa: Decimal | None = None
    # Notas que el user dejó en el record (o null).
    note: str | None = None


class RecentActivityDto(BaseModel):
    """Un item de actividad reciente (gasto, ingreso, día marcado, etc.)."""

    kind: ActivityKind
    description: str
    # null para gastos extracurriculares (sin bus asociado).
    bus_alias: str | None = None
    # null para day_worked / day_not_worked (no tienen monto).
    amount: Decimal | None = None
    # Categoría del gasto (str del enum) — null para no-gastos.
    category: str | None = None
    # Timestamp ISO 8601 con tz. El cliente formatea a "hace 12 min", etc.
    occurred_at: datetime


class HomeSnapshotDto(BaseModel):
    """Snapshot completo del HomeScreen — todo lo que la pantalla necesita."""

    today: date
    buses_today: list[BusTodayDto]
    recent_activity: list[RecentActivityDto]

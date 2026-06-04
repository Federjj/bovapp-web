from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from bovapp.models.expense import ExpenseCategory


class DashboardInsight(BaseModel):
    """Insight generado por LLM (Fase 12, cache Fase 14.A).

    `markdown` puede estar vacío si la llamada al LLM falla — el frontend lo
    trata como error suave.

    `generated_at` y `cached` se agregaron en Fase 14.A para soportar el
    cache server-side: el frontend muestra "Generado hace X" y un indicador
    sutil cuando el resultado viene de cache (vs recién regenerado por
    `?force=true`)."""

    kind: str
    period_desde: str | None = None
    period_hasta: str | None = None
    markdown: str
    snapshot: dict[str, Any]
    generated_at: datetime | None = None
    cached: bool = False


class DashboardBus(BaseModel):
    bus_id: int
    alias: str
    placa: str
    dias_trabajados: int
    dias_no_trabajados: int
    dias_sin_registro: int
    ganancia_bruta: Decimal  # ingresos
    total_gastos: Decimal
    ganancia_liquida: Decimal


class DashboardCategoryBreakdown(BaseModel):
    categoria: ExpenseCategory
    total: Decimal
    count: int


class DashboardRanking(BaseModel):
    most_worked_bus_id: int | None
    least_worked_bus_id: int | None
    most_profitable_bus_id: int | None
    least_profitable_bus_id: int | None


class DashboardTotals(BaseModel):
    ganancia_bruta: Decimal
    gastos_por_bus: Decimal
    gastos_generales: Decimal
    total_gastos: Decimal
    ganancia_liquida: Decimal
    dias_trabajados: int
    dias_no_trabajados: int
    dias_sin_registro: int


class DashboardSummary(BaseModel):
    desde: date
    hasta: date
    buses: list[DashboardBus]
    totals: DashboardTotals
    expenses_by_category: list[DashboardCategoryBreakdown]
    ranking: DashboardRanking


class TrendPoint(BaseModel):
    year: int
    month: int
    ganancia_bruta: Decimal
    total_gastos: Decimal
    ganancia_liquida: Decimal
    dias_trabajados: int


class DashboardTrend(BaseModel):
    points: list[TrendPoint]


# === Iter 2: proyecciones, caja chica, year-over-year ===


class ProjectionPoint(BaseModel):
    year: int
    month: int
    ganancia_bruta_estimada: Decimal
    total_gastos_estimado: Decimal
    ganancia_liquida_estimada: Decimal


class DashboardProjection(BaseModel):
    lookback_months: int
    months_ahead: int
    avg_ganancia_bruta: Decimal
    avg_total_gastos: Decimal
    avg_ganancia_liquida: Decimal
    points: list[ProjectionPoint]


class CajaChicaBusBreakdown(BaseModel):
    bus_id: int
    alias: str
    avg_monthly_expenses: Decimal


class DashboardCajaChica(BaseModel):
    lookback_months: int
    months_to_cover: int
    avg_monthly_expenses: Decimal  # total
    avg_monthly_expenses_por_bus: Decimal
    avg_monthly_expenses_generales: Decimal
    recommended_reserve: Decimal
    breakdown: list[CajaChicaBusBreakdown]


class YoYMonthPoint(BaseModel):
    month: int
    current_ganancia_bruta: Decimal
    current_total_gastos: Decimal
    current_ganancia_liquida: Decimal
    current_dias_trabajados: int
    previous_ganancia_bruta: Decimal
    previous_total_gastos: Decimal
    previous_ganancia_liquida: Decimal
    previous_dias_trabajados: int


class DashboardYearOverYear(BaseModel):
    current_year: int
    previous_year: int
    points: list[YoYMonthPoint]

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from bovapp.models.expense import ExpenseCategory
from bovapp.schemas.expense import ExpenseRead
from bovapp.schemas.extra_income import ExtraIncomeRead


class CalendarDay(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fecha: date
    trabajado: bool | None  # null = sin registro (gris en UI)
    tarifa_id: int | None
    tarifa_valor: Decimal | None
    notas: str | None
    record_id: int | None


class CalendarOverflowDay(BaseModel):
    """Día de OTRO mes que completa la semana lun–dom del grid del
    calendario. Se muestra traslúcido y editable (al clickearlo, la UI
    navega a su mes). Trae lo justo para pintar la celda: estado, tarifa,
    conteos y flags de marca de agua."""

    fecha: date
    trabajado: bool | None
    tarifa_valor: Decimal | None
    record_id: int | None
    expenses_count: int
    extras_count: int
    has_fuel: bool
    has_salary: bool


class CalendarExpenseGroup(BaseModel):
    categoria: ExpenseCategory
    total: Decimal
    count: int


class CalendarTotals(BaseModel):
    dias_trabajados: int
    dias_no_trabajados: int
    dias_sin_registro: int
    ganancia_bruta_tarifa: Decimal  # ingresos por tarifa × días trabajados
    extra_incomes_total: Decimal  # ingresos extra del mes
    ganancia_bruta_total: Decimal  # tarifa + extras
    perdida_potencial: Decimal
    total_gastos: Decimal
    ganancia_liquida: Decimal  # ganancia_bruta_total - total_gastos


class CalendarMonth(BaseModel):
    bus_id: int
    bus_alias: str
    year: int
    month: int
    days: list[CalendarDay]
    # Días de meses adyacentes que completan las semanas del grid (relleno
    # traslúcido). NO cuentan en los totales del mes.
    overflow_days: list[CalendarOverflowDay]
    expenses: list[ExpenseRead]
    expenses_by_category: list[CalendarExpenseGroup]
    extra_incomes: list[ExtraIncomeRead]
    totals: CalendarTotals
    monthly_note: str | None
    # Tarifa oficial del mes fijada por el user (banner del calendario).
    # None si aún no la fijó; el frontend puede caer al fallback visual
    # o simplemente mostrar "Sin fijar" con un CTA para configurarla.
    monthly_rate: Decimal | None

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
    expenses: list[ExpenseRead]
    expenses_by_category: list[CalendarExpenseGroup]
    extra_incomes: list[ExtraIncomeRead]
    totals: CalendarTotals
    monthly_note: str | None
    # Tarifa oficial del mes fijada por el user (banner del calendario).
    # None si aún no la fijó; el frontend puede caer al fallback visual
    # o simplemente mostrar "Sin fijar" con un CTA para configurarla.
    monthly_rate: Decimal | None

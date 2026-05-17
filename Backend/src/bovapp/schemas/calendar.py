from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from bovapp.models.expense import ExpenseCategory
from bovapp.schemas.expense import ExpenseRead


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
    ingresos: Decimal
    perdida_potencial: Decimal
    total_gastos: Decimal
    ganancia_neta: Decimal


class CalendarMonth(BaseModel):
    bus_id: int
    bus_alias: str
    year: int
    month: int
    days: list[CalendarDay]
    expenses: list[ExpenseRead]
    expenses_by_category: list[CalendarExpenseGroup]
    totals: CalendarTotals
    monthly_note: str | None

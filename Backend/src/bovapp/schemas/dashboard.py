from decimal import Decimal

from pydantic import BaseModel


class DashboardBus(BaseModel):
    bus_id: int
    alias: str
    placa: str
    dias_trabajados: int
    dias_no_trabajados: int
    dias_sin_registro: int
    ingresos: Decimal
    total_gastos: Decimal
    ganancia_neta: Decimal


class DashboardTotals(BaseModel):
    ingresos: Decimal
    gastos_por_bus: Decimal  # gastos asignados a algún bus
    gastos_generales: Decimal  # gastos sin bus_id
    total_gastos: Decimal
    ganancia_neta: Decimal
    dias_trabajados: int
    dias_no_trabajados: int


class DashboardMonth(BaseModel):
    year: int
    month: int
    buses: list[DashboardBus]
    totals: DashboardTotals

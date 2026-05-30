from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from bovapp.models.expense import ExpenseCategory, ExpenseScope


class ExpenseBase(BaseModel):
    bus_id: int | None = None
    fecha: date
    descripcion: str = Field(..., min_length=1)
    monto: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    categoria: ExpenseCategory = ExpenseCategory.OTRO
    created_by: str = Field(default="manual", max_length=20)


class ExpenseCreate(ExpenseBase):
    pass


class ExpenseBusShare(BaseModel):
    """Parte de un bus en un gasto compartido."""

    bus_id: int
    alias: str | None = None
    monto_parte: Decimal


class ExpenseBusShareInput(BaseModel):
    """Reparto de entrada al editar/crear un gasto compartido."""

    bus_id: int
    monto_parte: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)


class ExpenseUpdate(BaseModel):
    bus_id: int | None = None
    fecha: date | None = None
    descripcion: str | None = Field(None, min_length=1)
    monto: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2)
    categoria: ExpenseCategory | None = None
    # Para editar el alcance/reparto de un gasto (incluye compartidos) desde el
    # calendario o el módulo Gastos. Si `scope` es compartido, `buses` trae el
    # reparto (la suma de las partes debe coincidir con `monto`).
    scope: ExpenseScope | None = None
    buses: list[ExpenseBusShareInput] | None = None


class ExpenseRead(ExpenseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    scope: ExpenseScope = ExpenseScope.UN_BUS
    # Para gastos compartidos vistos desde el calendario de un bus: `monto` es la
    # PARTE de ese bus y `monto_total_compartido` es el monto original de la
    # factura repartida. Null para gastos normales.
    monto_total_compartido: Decimal | None = None
    # Reparto por bus (solo para compartidos; vacío en gastos normales).
    buses: list[ExpenseBusShare] = []


# ─────────── Módulo Gastos (Fase 9.2) ───────────


class ExpenseListItem(BaseModel):
    """Ítem enriquecido para el listado del módulo Gastos.

    `monto` es el monto TOTAL del gasto (el de la factura). Para compartidos,
    `buses` trae el reparto por bus. `invoice_id` indica si tiene factura
    vinculada (para el botón "Ver factura")."""

    id: int
    fecha: date
    descripcion: str
    monto: Decimal
    categoria: ExpenseCategory
    scope: ExpenseScope
    created_by: str
    # Para UN_BUS: el bus directo.
    bus_id: int | None = None
    bus_alias: str | None = None
    # Para compartidos: el reparto por bus.
    buses: list[ExpenseBusShare] = []
    # Factura vinculada (si la hay).
    invoice_id: int | None = None

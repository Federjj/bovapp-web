from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from bovapp.models.expense import ExpenseCategory


class ExpenseBase(BaseModel):
    bus_id: int | None = None
    fecha: date
    descripcion: str = Field(..., min_length=1)
    monto: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    categoria: ExpenseCategory = ExpenseCategory.OTRO
    created_by: str = Field(default="manual", max_length=20)


class ExpenseCreate(ExpenseBase):
    pass


class ExpenseUpdate(BaseModel):
    bus_id: int | None = None
    fecha: date | None = None
    descripcion: str | None = Field(None, min_length=1)
    monto: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2)
    categoria: ExpenseCategory | None = None


class ExpenseRead(ExpenseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int

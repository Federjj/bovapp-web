from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ExtraIncomeBase(BaseModel):
    bus_id: int
    fecha: date
    descripcion: str = Field(..., min_length=1)
    monto: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    created_by: str = Field(default="manual", max_length=20)


class ExtraIncomeCreate(ExtraIncomeBase):
    pass


class ExtraIncomeUpdate(BaseModel):
    bus_id: int | None = None
    fecha: date | None = None
    descripcion: str | None = Field(None, min_length=1)
    monto: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2)


class ExtraIncomeRead(ExtraIncomeBase):
    model_config = ConfigDict(from_attributes=True)

    id: int

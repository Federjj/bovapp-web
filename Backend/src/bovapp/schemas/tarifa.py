from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class TarifaBase(BaseModel):
    bus_id: int
    valor: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    fecha_inicio: date
    fecha_fin: date | None = None


class TarifaCreate(TarifaBase):
    pass


class TarifaUpdate(BaseModel):
    valor: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2)
    fecha_inicio: date | None = None
    fecha_fin: date | None = None


class TarifaRead(TarifaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int


class TarifaChangeRequest(BaseModel):
    bus_id: int
    fecha_inicio: date
    fecha_fin: date | None  # None = indefinido (sin tope superior)
    nuevo_valor: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)


class TarifaChangeResponse(BaseModel):
    tarifa: TarifaRead
    affected_records: int
    modified_tarifas: int
    deleted_tarifas: int

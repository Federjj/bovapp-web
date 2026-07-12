from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class MonthlyRateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bus_id: int
    year: int
    month: int
    valor: Decimal


class MonthlyRateUpsert(BaseModel):
    """Payload para PUT /api/monthly-rates. Idempotente: crea si no existe,
    actualiza si ya existe (por unique bus_id + year + month)."""

    bus_id: int
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    valor: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)

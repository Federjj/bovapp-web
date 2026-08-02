from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

# Regex para validar hex color en formato #RRGGBB (case-insensitive).
_HEX_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"


class BusBase(BaseModel):
    placa: str = Field(..., min_length=1, max_length=20)
    alias: str = Field(..., min_length=1, max_length=20)
    modelo: str | None = None
    # Color hex #RRGGBB. Opcional al crear/actualizar (si no lo mandan,
    # el backend auto-asigna de la paleta según orden de creación).
    color: str | None = Field(None, pattern=_HEX_COLOR_PATTERN)
    # Sueldo del chofer de este bus (liquidación semanal). None = usar el
    # default del cálculo. Ver services/payroll.py.
    sueldo_diario: Decimal | None = Field(None, ge=0)
    monto_por_viaje: Decimal | None = Field(None, ge=0)


class BusCreate(BusBase):
    pass


class BusUpdate(BaseModel):
    placa: str | None = Field(None, min_length=1, max_length=20)
    alias: str | None = Field(None, min_length=1, max_length=20)
    modelo: str | None = None
    color: str | None = Field(None, pattern=_HEX_COLOR_PATTERN)
    sueldo_diario: Decimal | None = Field(None, ge=0)
    monto_por_viaje: Decimal | None = Field(None, ge=0)


class BusRead(BusBase):
    model_config = ConfigDict(from_attributes=True)

    id: int

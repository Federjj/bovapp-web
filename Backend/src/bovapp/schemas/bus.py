from pydantic import BaseModel, ConfigDict, Field


class BusBase(BaseModel):
    placa: str = Field(..., min_length=1, max_length=20)
    alias: str = Field(..., min_length=1, max_length=20)
    modelo: str | None = None


class BusCreate(BusBase):
    pass


class BusUpdate(BaseModel):
    placa: str | None = Field(None, min_length=1, max_length=20)
    alias: str | None = Field(None, min_length=1, max_length=20)
    modelo: str | None = None


class BusRead(BusBase):
    model_config = ConfigDict(from_attributes=True)

    id: int

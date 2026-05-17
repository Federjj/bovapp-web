from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class DailyRecordBase(BaseModel):
    bus_id: int
    fecha: date
    trabajado: bool = False
    tarifa_aplicada_id: int | None = None
    notas: str | None = None
    created_by: str = Field(default="manual", max_length=20)


class DailyRecordCreate(DailyRecordBase):
    pass


class DailyRecordUpdate(BaseModel):
    trabajado: bool | None = None
    tarifa_aplicada_id: int | None = None
    notas: str | None = None


class DailyRecordRead(DailyRecordBase):
    model_config = ConfigDict(from_attributes=True)

    id: int

from pydantic import BaseModel, ConfigDict, Field


class MonthlyNoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bus_id: int
    year: int
    month: int
    contenido: str


class MonthlyNoteUpsert(BaseModel):
    bus_id: int
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    contenido: str

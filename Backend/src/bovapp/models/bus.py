from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.daily_record import DailyRecord
    from bovapp.models.expense import Expense
    from bovapp.models.tarifa import Tarifa


class Bus(Base, TimestampMixin):
    __tablename__ = "buses"

    id: Mapped[int] = mapped_column(primary_key=True)
    placa: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    alias: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    modelo: Mapped[str | None] = mapped_column(String(100))

    tarifas: Mapped[list["Tarifa"]] = relationship(
        back_populates="bus", cascade="all, delete-orphan"
    )
    records: Mapped[list["DailyRecord"]] = relationship(
        back_populates="bus", cascade="all, delete-orphan"
    )
    expenses: Mapped[list["Expense"]] = relationship(back_populates="bus")

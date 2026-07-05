from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.daily_record import DailyRecord
    from bovapp.models.expense import Expense
    from bovapp.models.tarifa import Tarifa


class Bus(Base, TimestampMixin):
    __tablename__ = "buses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    placa: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    alias: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    modelo: Mapped[str | None] = mapped_column(String(100))
    # Color hex (#RRGGBB) para identificación visual del bus en el
    # calendario, dashboard, etc. Se auto-asigna en el create si el
    # user no lo especifica; puede cambiarse desde el BusModal.
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)

    tarifas: Mapped[list["Tarifa"]] = relationship(
        back_populates="bus", cascade="all, delete-orphan"
    )
    records: Mapped[list["DailyRecord"]] = relationship(
        back_populates="bus", cascade="all, delete-orphan"
    )
    expenses: Mapped[list["Expense"]] = relationship(back_populates="bus")

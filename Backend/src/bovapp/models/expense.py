import enum
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Date, Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.bus import Bus


class ExpenseCategory(str, enum.Enum):
    LLANTAS = "llantas"
    COMBUSTIBLE = "combustible"
    SUELDO = "sueldo"
    MANTENIMIENTO = "mantenimiento"
    REPUESTOS = "repuestos"
    SOAT_SEGURO = "soat_seguro"
    PEAJE = "peaje"
    OTRO = "otro"


class Expense(Base, TimestampMixin):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    bus_id: Mapped[int | None] = mapped_column(
        ForeignKey("buses.id", ondelete="SET NULL"), index=True
    )
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    categoria: Mapped[ExpenseCategory] = mapped_column(
        Enum(ExpenseCategory, name="expense_category"),
        nullable=False,
        default=ExpenseCategory.OTRO,
    )
    created_by: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")

    bus: Mapped["Bus | None"] = relationship(back_populates="expenses")

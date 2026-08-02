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
    # Adelanto de sueldo AL CHOFER de un bus. Separado de `sueldo` (que
    # puede ser el contador u otro) para que la liquidación semanal del
    # chofer reste SOLO estos adelantos y no se confunda con otros sueldos.
    ADELANTO_SUELDO = "adelanto_sueldo"
    MANTENIMIENTO = "mantenimiento"
    REPUESTOS = "repuestos"
    SOAT_SEGURO = "soat_seguro"
    PEAJE = "peaje"
    OTRO = "otro"


class ExpenseScope(str, enum.Enum):
    """A qué se atribuye el gasto (Fase 9).

    - UN_BUS: gasto de un solo bus (usa `bus_id`). Se descuenta entero a ese bus.
    - VARIOS_BUSES: compartido entre algunos buses (usa la tabla `expense_buses`
      con la parte de cada uno). `bus_id` queda en null.
    - TODOS_LOS_BUSES: compartido entre todos los buses al momento de registrar
      (foto fija; también usa `expense_buses`). `bus_id` queda en null.
    - EXTRACURRICULAR: gasto del negocio sin bus (administrativo). `bus_id` null,
      sin partes. Solo cuenta en el total del negocio.
    """

    UN_BUS = "un_bus"
    VARIOS_BUSES = "varios_buses"
    TODOS_LOS_BUSES = "todos_los_buses"
    EXTRACURRICULAR = "extracurricular"


# Scopes que reparten el monto entre varios buses vía la tabla puente.
SHARED_SCOPES = (ExpenseScope.VARIOS_BUSES, ExpenseScope.TODOS_LOS_BUSES)


class Expense(Base, TimestampMixin):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    # `bus_id` solo se usa para UN_BUS. Para compartidos/extracurricular es null
    # (los compartidos reparten vía `bus_links`).
    bus_id: Mapped[int | None] = mapped_column(
        ForeignKey("buses.id", ondelete="SET NULL"), index=True
    )
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    # `monto` = monto TOTAL del gasto (el de la factura). Para compartidos, la
    # suma de las partes (`expense_buses.monto_parte`) debe dar este total.
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    categoria: Mapped[ExpenseCategory] = mapped_column(
        Enum(ExpenseCategory, name="expense_category"),
        nullable=False,
        default=ExpenseCategory.OTRO,
    )
    scope: Mapped[ExpenseScope] = mapped_column(
        Enum(ExpenseScope, name="expense_scope"),
        nullable=False,
        default=ExpenseScope.UN_BUS,
    )
    created_by: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")

    bus: Mapped["Bus | None"] = relationship(back_populates="expenses")
    # Partes por bus (solo para gastos compartidos). Borrado en cascada.
    bus_links: Mapped[list["ExpenseBus"]] = relationship(
        back_populates="expense",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ExpenseBus(Base):
    """Reparto de un gasto compartido entre buses (Fase 9).

    Una fila por bus que comparte el gasto, con `monto_parte` = lo que le toca a
    ese bus. La suma de las partes de un gasto = `expense.monto`.
    """

    __tablename__ = "expense_buses"

    expense_id: Mapped[int] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), primary_key=True
    )
    bus_id: Mapped[int] = mapped_column(
        ForeignKey("buses.id", ondelete="CASCADE"), primary_key=True
    )
    monto_parte: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    expense: Mapped["Expense"] = relationship(back_populates="bus_links")

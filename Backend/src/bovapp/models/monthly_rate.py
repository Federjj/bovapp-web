"""MonthlyRate — la "tarifa oficial del mes" que fija el user.

Vs `Tarifa` (rango arbitrario con `fecha_inicio` / `fecha_fin`), esta
tabla guarda UNA decisión explícita del user por (bus, año, mes):
"la tarifa de este mes es S/ X".

Usada por el Excel report como N7 y por Sia como referencia cuando el
user pregunta "cuál es la tarifa". Los cambios de tarifa por rango o
por día individual (via `Tarifa`) NO tocan esta tabla — son overrides
puntuales que aparecen como ajustes en el reporte.
"""
from typing import TYPE_CHECKING
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ForeignKey, Integer, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.bus import Bus


class MonthlyRate(Base, TimestampMixin):
    __tablename__ = "monthly_rates"
    __table_args__ = (
        UniqueConstraint(
            "bus_id", "year", "month", name="uq_monthly_rate_bus_year_month",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    bus_id: Mapped[int] = mapped_column(
        ForeignKey("buses.id", ondelete="CASCADE"), index=True, nullable=False,
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    valor: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    bus: Mapped["Bus"] = relationship()

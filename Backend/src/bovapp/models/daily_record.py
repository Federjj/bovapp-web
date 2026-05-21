from datetime import date
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.bus import Bus
    from bovapp.models.tarifa import Tarifa


class DailyRecord(Base, TimestampMixin):
    __tablename__ = "daily_records"
    __table_args__ = (UniqueConstraint("bus_id", "fecha", name="uq_daily_record_bus_fecha"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    bus_id: Mapped[int] = mapped_column(ForeignKey("buses.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    trabajado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tarifa_aplicada_id: Mapped[int | None] = mapped_column(
        ForeignKey("tarifas.id", ondelete="SET NULL")
    )
    notas: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")

    bus: Mapped["Bus"] = relationship(back_populates="records")
    tarifa_aplicada: Mapped["Tarifa | None"] = relationship(back_populates="records")

"""Modelo User (UUID) — preparado para autenticación multi-usuario en el futuro.

Por ahora single-tenant: hay UN solo user `is_default=true` y todos los datos
de negocio (buses, gastos, etc.) están asociados a ese user_id. Cuando agreguemos
auth real, los datos ya están bien asociados — solo hay que agregar
password_hash + sesiones + UI de login.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.business_profile import BusinessProfile


class User(Base, TimestampMixin):
    """Usuario del sistema con autenticación.

    - `password_hash`: bcrypt. NULL solo durante migración inicial; al primer
      bootstrap o creación via /api/auth/register se setea siempre.
    - `is_superadmin`: solo este rol puede crear nuevos users vía /api/auth/register.
    - `is_default`: heredado de Fase 5.6 — marcaba al user "Ramiro" original.
      Cuando todo migre a multi-user, se puede despreciar.
    """

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_superadmin: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="Si es true, puede crear otros usuarios via /api/auth/register",
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="Heredado de migración inicial single-tenant. Eventualmente deprecable.",
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    business_profile: Mapped["BusinessProfile | None"] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

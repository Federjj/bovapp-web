"""Perfil de negocio asociado a un User (1:1).

Contiene los datos comerciales/legales del usuario que el LLM usa para
rellenar contratos, cotizaciones, facturas y otros documentos. Todos los
campos son OPCIONALES porque el usuario los va llenando de a poco.
"""
from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.user import User


# Régimenes tributarios peruanos. Si en el futuro hace falta agregar uno
# (RUS especial, etc.) se agrega acá y se hace migración.
REGIMENES_TRIBUTARIOS = ["NRUS", "RER", "MYPE", "General", "Otro"]


class BusinessProfile(Base, TimestampMixin):
    """Datos del negocio del usuario.

    Almacenados con campos individuales (en vez de un JSONB) para que sean
    fáciles de filtrar/validar y que el LLM pueda referenciarlos por nombre
    explícito en sus tools.
    """

    __tablename__ = "business_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )

    # ─── Identidad comercial ───
    razon_social: Mapped[str | None] = mapped_column(String(255))
    ruc: Mapped[str | None] = mapped_column(String(11), index=True)
    giro_negocio: Mapped[str | None] = mapped_column(String(255))
    regimen_tributario: Mapped[str | None] = mapped_column(String(40))  # NRUS|RER|MYPE|General|Otro

    # ─── Dirección fiscal ───
    direccion: Mapped[str | None] = mapped_column(Text)
    ciudad: Mapped[str | None] = mapped_column(String(120))
    provincia: Mapped[str | None] = mapped_column(String(120))

    # ─── Contacto ───
    telefono: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))

    # ─── Representante legal (campos separados como pidió el usuario) ───
    # En Perú es común tener hasta 3 nombres + 2 apellidos. Los guardamos por
    # separado para que el LLM pueda armar saludos formales tipo "Don Ramiro
    # Pérez Gómez" o iniciales según haga falta.
    rep_primer_nombre: Mapped[str | None] = mapped_column(String(80))
    rep_segundo_nombre: Mapped[str | None] = mapped_column(String(80))
    rep_tercer_nombre: Mapped[str | None] = mapped_column(String(80))
    rep_apellido_paterno: Mapped[str | None] = mapped_column(String(80))
    rep_apellido_materno: Mapped[str | None] = mapped_column(String(80))
    rep_dni: Mapped[str | None] = mapped_column(String(8))
    rep_cargo: Mapped[str | None] = mapped_column(String(120))

    # ─── Bancario ───
    # "<banco> <número de cuenta>": con el nombre completo del banco no entraba
    # en 40 caracteres (migración e8c2f4a6b971). La API valida el mismo largo.
    cuenta_bancaria: Mapped[str | None] = mapped_column(String(120))
    # Solo los 20 dígitos: la API acepta espacios y guiones y los quita.
    cci: Mapped[str | None] = mapped_column(String(20))

    # ─── Assets persistentes ───
    # Paths relativos al directorio base de business_assets (no rutas absolutas
    # para que sean portables entre containers). Ej: "{user_id}/logo.png".
    # Los archivos viven en `/app/data/business_assets/`.
    logo_path: Mapped[str | None] = mapped_column(String(255))
    letterhead_path: Mapped[str | None] = mapped_column(String(255))
    letterhead_mime: Mapped[str | None] = mapped_column(String(80))  # pdf | docx

    user: Mapped["User"] = relationship(back_populates="business_profile")

    @property
    def nombre_completo_representante(self) -> str | None:
        """Helper: nombres + apellidos del representante en orden natural.

        Devuelve None si no hay nombre principal. Útil para que el LLM y los
        templates de slides puedan obtener un "nombre listo" sin armarlo a mano.
        """
        partes = [
            self.rep_primer_nombre,
            self.rep_segundo_nombre,
            self.rep_tercer_nombre,
            self.rep_apellido_paterno,
            self.rep_apellido_materno,
        ]
        joined = " ".join(p.strip() for p in partes if p and p.strip())
        return joined or None

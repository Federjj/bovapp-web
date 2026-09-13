"""SharedLink (Fase 15 — compartir presentaciones por link público).

Un link "capability": el token es un secreto imposible de adivinar
(`secrets.token_urlsafe(32)` → 256 bits). Quien tiene el link puede VER el
recurso (una presentación de slides); quien no lo tiene, no puede encontrarlo.

DECISIONES CLAVE:
  - El endpoint público NO usa auth ni cookies: solo lee ESE recurso por token.
    Nunca toca la sesión del visitante, nunca lista nada, nunca acepta
    template/data por la URL. La única superficie es "dame el HTML de este
    token".
  - `resource_type` deja la puerta abierta a compartir otros recursos en el
    futuro (ej. "document"), pero por ahora solo "slide_preview".
  - `resource_id` guarda el `preview_id` (string). El HTML se reconstruye desde
    `Message.tool_calls` del DUEÑO (`user_id`) igual que el preview autenticado.
  - Permanente hasta revocar: `revoked_at` NULL = activo. Al revocar, el link
    deja de servir (404). No hay TTL automático.
  - Idempotente: si el usuario ya tiene un link ACTIVO para ese recurso, se
    reutiliza (no se crea otro). Los revocados quedan en la tabla como historial
    y su token nunca vuelve a servir.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from bovapp.models.base import Base

# Tipos de recurso compartibles. Por ahora solo presentaciones.
SHARE_RESOURCE_TYPES = ("slide_preview",)


class SharedLink(Base):
    """Un link público de solo-lectura para un recurso del usuario."""

    __tablename__ = "shared_links"

    id: Mapped[int] = mapped_column(primary_key=True)

    # El secreto. UNIQUE ya crea el índice usado por el lookup público (siempre
    # por token), así que no agregamos otro índice sobre la misma columna.
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)

    # Dueño del recurso. Se usa para reconstruir el preview desde SUS mensajes.
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # "slide_preview" (futuro: "document"). Ver SHARE_RESOURCE_TYPES.
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)

    # Referencia al recurso: el `preview_id` como string.
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    # NULL = activo. Con valor = revocado (deja de servir).
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Telemetría best-effort: cuántas veces se abrió y cuándo por última vez.
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    view_count: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)

    __table_args__ = (
        # Lookup del link activo de un recurso (para reusar en vez de crear otro).
        Index(
            "ix_shared_links_owner_resource",
            "user_id",
            "resource_type",
            "resource_id",
        ),
    )

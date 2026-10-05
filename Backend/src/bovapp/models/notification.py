"""Modelo Notification (Fase 10.4).

Notificaciones del sistema para el usuario. Por ahora exclusivamente para
vencimientos de documentos (SOAT, RT, pólizas, contratos), pero el diseño
soporta otros kinds en el futuro (ej. recordatorios, alertas de gastos
inusuales, etc.).

Generadas por el scheduler de background (`services/notifications_scheduler.py`)
que corre cada N horas y reconcilia las notificaciones con el estado actual
de la BD:
  - Si un documento vence en ≤45 días → notificación EXPIRING_SOON (warn).
  - Si un documento ya venció → notificación EXPIRED (error).
  - Si la situación cambió (ej. el usuario renovó el SOAT y la fecha ahora
    está lejos), la notif vieja se elimina automáticamente.

El usuario puede:
  - VER la lista (`/api/notifications`)
  - MARCAR como leída (`seen_at`)
  - DESCARTAR / archivar (`dismissed_at`) — la oculta y el scheduler no la
    recrea, salvo que el documento se edite después o pase a otro kind
    (de "por vencer" a "vencido").

Convenciones:
  - Para mantener idempotencia, hay un índice único parcial sobre
    `(user_id, kind, related_document_id) WHERE dismissed_at IS NULL`.
    Eso evita que el scheduler cree duplicados de la misma notificación
    en cada pasada.
"""
from __future__ import annotations

import enum
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from bovapp.models.base import Base, TimestampMixin


class NotificationKind(str, enum.Enum):
    """Tipo de evento que disparó la notificación."""

    DOCUMENT_EXPIRING_SOON = "document_expiring_soon"
    DOCUMENT_EXPIRED = "document_expired"


class NotificationSeverity(str, enum.Enum):
    """Severidad visual. Determina el color/ícono en el frontend."""

    INFO = "info"
    WARN = "warn"
    ERROR = "error"


class Notification(Base, TimestampMixin):
    """Una notificación al usuario.

    `related_document_id` es opcional para permitir notificaciones futuras
    no atadas a un documento específico (ej. alertas generales del sistema).
    Para las de Fase 10.4 siempre va a estar populated.
    """

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    kind: Mapped[NotificationKind] = mapped_column(
        Enum(NotificationKind, name="notification_kind"),
        nullable=False,
        index=True,
    )
    severity: Mapped[NotificationSeverity] = mapped_column(
        Enum(NotificationSeverity, name="notification_severity"),
        nullable=False,
        default=NotificationSeverity.INFO,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)

    # Documento al que apunta la notificación. ON DELETE CASCADE: si el doc se
    # borra, sus notificaciones también — no tiene sentido mantenerlas.
    related_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )

    # Timestamps de interacción del usuario:
    #   seen_at: pasó por la página de notificaciones (o tocó el ítem).
    #   dismissed_at: descartó explícitamente la notif (botón "✕").
    seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dismissed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    # `triggered_at` es cuando el scheduler la creó/actualizó por última vez.
    # Distinto de created_at: usamos esto para reportar "hace cuánto" sin que
    # se vea raro si la notif fue refrescada (mismo doc, mismo kind, body
    # actualizado).
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

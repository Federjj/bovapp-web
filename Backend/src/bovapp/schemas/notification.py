"""Schemas Pydantic para notifications (Fase 10.4)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from bovapp.models.notification import NotificationKind, NotificationSeverity


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: NotificationKind
    severity: NotificationSeverity
    title: str
    body: str | None = None
    related_document_id: int | None = None
    # Para conveniencia del frontend: si el doc relacionado existe, su nombre.
    # Se popula manualmente desde el endpoint (no es columna real).
    related_document_name: str | None = None

    seen_at: datetime | None = None
    dismissed_at: datetime | None = None
    triggered_at: datetime
    created_at: datetime
    updated_at: datetime


class NotificationCounts(BaseModel):
    """Counters para el badge del sidebar."""

    total: int
    unread: int  # seen_at IS NULL AND dismissed_at IS NULL

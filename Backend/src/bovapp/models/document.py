"""Módulo Documentos — archivos generales que el usuario sube y organiza en
carpetas anidadas. Sia los puede leer (Fase 10.3) para responder consultas tipo
"cuándo vence la RT del k1r".

Diferencia con Invoice: Invoice es específico para comprobantes (con OCR y
metadata fiscal). Document es genérico — cualquier archivo (PDF, DOCX, XLSX,
imagen, etc.) con nombre, descripción, vencimiento opcional y asociación
opcional a bus(es) o "general" (sin bus).
"""
from __future__ import annotations

import enum
from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from bovapp.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from bovapp.models.bus import Bus


class DocumentScope(str, enum.Enum):
    """Alcance del documento — análogo a `ExpenseScope`."""

    UN_BUS = "un_bus"  # asociado a un bus específico (`bus_id` seteado)
    VARIOS_BUSES = "varios_buses"  # reparto en `document_buses`
    TODOS_LOS_BUSES = "todos_los_buses"  # toda la flota
    GENERAL = "general"  # documento del negocio sin bus (RUC, licencia empresa, etc.)


class Folder(Base, TimestampMixin):
    """Carpeta para organizar documentos. Soporta árbol con
    `parent_folder_id` (self-ref). Una carpeta sin parent es raíz."""

    __tablename__ = "folders"
    __table_args__ = (
        # Sin duplicados con el mismo nombre dentro del mismo parent (incluida raíz).
        UniqueConstraint(
            "user_id", "parent_folder_id", "name", name="uq_folder_user_parent_name"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Self-ref: NULL = carpeta raíz.
    parent_folder_id: Mapped[int | None] = mapped_column(
        ForeignKey("folders.id", ondelete="CASCADE"), index=True
    )

    parent: Mapped["Folder | None"] = relationship(
        "Folder", remote_side="Folder.id", back_populates="children"
    )
    children: Mapped[list["Folder"]] = relationship(
        "Folder", back_populates="parent", cascade="all, delete-orphan"
    )


class Document(Base, TimestampMixin):
    """Archivo genérico subido por el usuario (PDF, DOCX, imagen, etc.).

    Storage en disco: `/app/data/documents/{user_id}/{document_id}.{ext}` (no
    expira). El texto extraído al subir se cachea en `extracted_text` para que
    Sia pueda leerlo sin re-parsear.
    """

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    folder_id: Mapped[int | None] = mapped_column(
        ForeignKey("folders.id", ondelete="SET NULL"), index=True
    )

    # ─────────── Metadata del usuario ───────────
    # Nombre visible (el user lo pone — ej. "SOAT K1R", "RT G5S 2026"). Es
    # buscable y Sia lo usa para identificar el contenido sin tipo enum.
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, index=True)

    # ─────────── Archivo en disco ───────────
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    file_mime: Mapped[str] = mapped_column(String(80), nullable=False)
    # Extensión normalizada (jpg, pdf, docx, etc.) — para filtrado rápido.
    file_extension: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    file_size_bytes: Mapped[int] = mapped_column(nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    # Hash para dedupe exacto y cache.
    file_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    # Texto extraído al subir (PDF/DOCX/PPTX/XLSX/XML). Para imágenes queda
    # null — Sia usa Vision on-demand. Cacheado para no re-parsear al consultar.
    extracted_text: Mapped[str | None] = mapped_column(Text)

    # Fecha de subida (auto-set). Heredamos created_at del TimestampMixin pero
    # exponemos fecha_subida explícito como alias semántico para los schemas.
    fecha_subida: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # ─────────── Asociación a bus(es) ───────────
    scope: Mapped[DocumentScope] = mapped_column(
        Enum(DocumentScope, name="document_scope"),
        nullable=False,
        default=DocumentScope.GENERAL,
        index=True,
    )
    # Para scope=UN_BUS apunta al bus directo. Para varios/todos/general queda null
    # y se usa la tabla document_buses (si aplica).
    bus_id: Mapped[int | None] = mapped_column(
        ForeignKey("buses.id", ondelete="SET NULL"), index=True
    )

    # ─────────── Relations ───────────
    bus: Mapped["Bus | None"] = relationship()
    folder: Mapped["Folder | None"] = relationship()
    bus_links: Mapped[list["DocumentBus"]] = relationship(
        cascade="all, delete-orphan",
        lazy="selectin",
        back_populates="document",
    )


class DocumentBus(Base):
    """Join table para documentos compartidos entre varios buses (scope =
    VARIOS_BUSES o TODOS_LOS_BUSES). Sin monto_parte — los documentos no se
    "reparten", solo aplican a ese set de buses."""

    __tablename__ = "document_buses"

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    bus_id: Mapped[int] = mapped_column(
        ForeignKey("buses.id", ondelete="CASCADE"), primary_key=True
    )

    document: Mapped["Document"] = relationship(back_populates="bus_links")
    bus: Mapped["Bus"] = relationship()


# Sentinel para filtros: scopes que SÍ involucran buses.
DOCUMENT_BUS_SCOPES = (
    DocumentScope.UN_BUS,
    DocumentScope.VARIOS_BUSES,
    DocumentScope.TODOS_LOS_BUSES,
)

"""Schemas pydantic para el módulo Documentos (Fase 10.1)."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from bovapp.models.document import DocumentScope


# ─────────────────────── Folders ───────────────────────


class FolderCreate(BaseModel):
    """Crea una carpeta. `parent_folder_id` null → carpeta raíz."""

    name: str = Field(..., min_length=1, max_length=120)
    parent_folder_id: int | None = None


class FolderUpdate(BaseModel):
    """Renombrar / mover una carpeta. Para mover a raíz pasá `parent_folder_id=null`
    explícito (pydantic lo distingue de "no pasado")."""

    name: str | None = Field(None, min_length=1, max_length=120)
    parent_folder_id: int | None = None


class FolderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_folder_id: int | None = None
    created_at: datetime
    updated_at: datetime


# ─────────────────────── Documents ───────────────────────


class DocumentBusShare(BaseModel):
    """Bus al que está asociado un documento compartido."""

    bus_id: int
    alias: str | None = None


class DocumentUpdate(BaseModel):
    """Editar metadata de un documento (NO reemplaza el archivo)."""

    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    fecha_vencimiento: date | None = None
    folder_id: int | None = None
    scope: DocumentScope | None = None
    bus_id: int | None = None
    # Lista de bus_ids para scope=VARIOS_BUSES. Para TODOS_LOS_BUSES se
    # auto-arma con los buses del usuario; no hace falta pasarla.
    bus_ids: list[int] | None = None


class DocumentRead(BaseModel):
    """Vista de un documento para listado y detalle."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    fecha_subida: datetime
    fecha_vencimiento: date | None = None

    folder_id: int | None = None

    file_mime: str
    file_extension: str
    file_size_bytes: int
    original_filename: str

    scope: DocumentScope
    bus_id: int | None = None
    # Lista de buses asociados — para UN_BUS trae 1 entry, para VARIOS/TODOS
    # trae N. Para GENERAL queda vacío.
    buses: list[DocumentBusShare] = []

    # `extracted_text` NO se incluye por default — puede ser muy grande. Se
    # accede vía endpoint dedicado o desde la tool de Sia (Fase 10.3).

    created_at: datetime
    updated_at: datetime

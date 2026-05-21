"""Endpoints del perfil del negocio (datos del usuario).

Hoy single-tenant: opera sobre el BusinessProfile del user default. Cuando
agreguemos auth, se usará el user_id de la sesión vía `get_current_user_id`.
"""
from __future__ import annotations

import logging
import mimetypes
import os
from pathlib import Path
from typing import Any, Literal

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field, constr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import REGIMENES_TRIBUTARIOS, BusinessProfile, User
from bovapp.services.auth import get_current_user, require_csrf

logger = logging.getLogger(__name__)

router = APIRouter()


# Path persistente para los assets (logo + hoja membretada). Persistente
# (NO /tmp) porque sobreviven reinicio de container.
ASSETS_BASE = Path("/app/data/business_assets")
ASSETS_BASE.mkdir(parents=True, exist_ok=True)

# Tipos aceptados
ALLOWED_LOGO_MIMES = {"image/png", "image/jpeg", "image/svg+xml", "image/webp"}
ALLOWED_LETTERHEAD_MIMES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # docx
}
MAX_LOGO_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_LETTERHEAD_BYTES = 5 * 1024 * 1024  # 5 MB


# ─────────── Schemas ───────────


class BusinessProfileRead(BaseModel):
    """Respuesta de GET /api/business/profile. Incluye todos los campos."""

    razon_social: str | None
    ruc: str | None
    giro_negocio: str | None
    regimen_tributario: str | None
    direccion: str | None
    ciudad: str | None
    provincia: str | None
    telefono: str | None
    email: str | None
    rep_primer_nombre: str | None
    rep_segundo_nombre: str | None
    rep_tercer_nombre: str | None
    rep_apellido_paterno: str | None
    rep_apellido_materno: str | None
    rep_dni: str | None
    rep_cargo: str | None
    cuenta_bancaria: str | None
    cci: str | None
    has_logo: bool = False
    has_letterhead: bool = False
    letterhead_mime: str | None = None
    nombre_completo_representante: str | None = None

    @classmethod
    def from_model(cls, bp: BusinessProfile) -> "BusinessProfileRead":
        return cls(
            razon_social=bp.razon_social,
            ruc=bp.ruc,
            giro_negocio=bp.giro_negocio,
            regimen_tributario=bp.regimen_tributario,
            direccion=bp.direccion,
            ciudad=bp.ciudad,
            provincia=bp.provincia,
            telefono=bp.telefono,
            email=bp.email,
            rep_primer_nombre=bp.rep_primer_nombre,
            rep_segundo_nombre=bp.rep_segundo_nombre,
            rep_tercer_nombre=bp.rep_tercer_nombre,
            rep_apellido_paterno=bp.rep_apellido_paterno,
            rep_apellido_materno=bp.rep_apellido_materno,
            rep_dni=bp.rep_dni,
            rep_cargo=bp.rep_cargo,
            cuenta_bancaria=bp.cuenta_bancaria,
            cci=bp.cci,
            has_logo=bool(bp.logo_path),
            has_letterhead=bool(bp.letterhead_path),
            letterhead_mime=bp.letterhead_mime,
            nombre_completo_representante=bp.nombre_completo_representante,
        )


class BusinessProfileUpdate(BaseModel):
    """Body del PUT. Todos los campos opcionales (parche parcial)."""

    razon_social: str | None = None
    ruc: constr(min_length=11, max_length=11) | None = None  # type: ignore[valid-type]
    giro_negocio: str | None = None
    regimen_tributario: Literal["NRUS", "RER", "MYPE", "General", "Otro"] | None = None
    direccion: str | None = None
    ciudad: str | None = None
    provincia: str | None = None
    telefono: str | None = None
    email: str | None = None
    rep_primer_nombre: str | None = None
    rep_segundo_nombre: str | None = None
    rep_tercer_nombre: str | None = None
    rep_apellido_paterno: str | None = None
    rep_apellido_materno: str | None = None
    rep_dni: constr(min_length=8, max_length=8) | None = None  # type: ignore[valid-type]
    rep_cargo: str | None = None
    cuenta_bancaria: str | None = None
    cci: constr(min_length=20, max_length=20) | None = None  # type: ignore[valid-type]


# ─────────── Helpers ───────────


async def _get_or_create_profile(db: AsyncSession, user: User) -> BusinessProfile:
    """Devuelve el BusinessProfile del user. Lo crea si no existe."""
    bp = (
        await db.execute(
            select(BusinessProfile).where(BusinessProfile.user_id == user.id)
        )
    ).scalar_one_or_none()
    if bp is None:
        bp = BusinessProfile(user_id=user.id)
        db.add(bp)
        await db.flush()
    return bp


# ─────────── Endpoints ───────────


@router.get("/profile", response_model=BusinessProfileRead)
async def get_profile(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> BusinessProfileRead:
    """Devuelve el perfil del negocio del usuario actual."""
    bp = await _get_or_create_profile(db, current_user)
    return BusinessProfileRead.from_model(bp)


@router.put(
    "/profile",
    response_model=BusinessProfileRead,
    dependencies=[Depends(require_csrf)],
)
async def update_profile(
    payload: BusinessProfileUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> BusinessProfileRead:
    """Actualiza campos del perfil. Todos los campos son opcionales (PATCH semántico)."""
    bp = await _get_or_create_profile(db, current_user)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(bp, field, value)
    await db.commit()
    await db.refresh(bp)
    return BusinessProfileRead.from_model(bp)


# ─────────── Logo upload/download ───────────


@router.post(
    "/profile/logo",
    response_model=BusinessProfileRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_logo(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> BusinessProfileRead:
    """Sube/reemplaza el logo de la empresa."""
    if file.content_type and file.content_type not in ALLOWED_LOGO_MIMES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Tipo de logo no permitido: {file.content_type}. Acepto PNG, JPG, SVG o WEBP.",
        )
    data = await file.read()
    if len(data) > MAX_LOGO_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Logo demasiado grande (máximo {MAX_LOGO_BYTES // 1024} KB)",
        )

    bp = await _get_or_create_profile(db, current_user)
    user_dir = ASSETS_BASE / str(bp.user_id)
    user_dir.mkdir(parents=True, exist_ok=True)

    # Determinar extensión: del filename o del MIME
    ext = (
        os.path.splitext(file.filename or "")[1].lower()
        or mimetypes.guess_extension(file.content_type or "") or ".bin"
    )
    # Si había logo anterior con otra extensión, borrarlo para no acumular
    if bp.logo_path:
        old = ASSETS_BASE / bp.logo_path
        if old.exists() and old != user_dir / f"logo{ext}":
            old.unlink(missing_ok=True)

    rel_path = f"{bp.user_id}/logo{ext}"
    (ASSETS_BASE / rel_path).write_bytes(data)
    bp.logo_path = rel_path
    await db.commit()
    await db.refresh(bp)
    return BusinessProfileRead.from_model(bp)


@router.get("/profile/logo")
async def download_logo(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Sirve el logo de la empresa."""
    bp = await _get_or_create_profile(db, current_user)
    if not bp.logo_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sin logo cargado")
    path = ASSETS_BASE / bp.logo_path
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo del logo no encontrado en disco")
    mime, _ = mimetypes.guess_type(str(path))
    return Response(
        content=path.read_bytes(),
        media_type=mime or "application/octet-stream",
        headers={"Cache-Control": "private, max-age=600"},
    )


@router.delete(
    "/profile/logo",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_logo(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Elimina el logo del perfil."""
    bp = await _get_or_create_profile(db, current_user)
    if bp.logo_path:
        (ASSETS_BASE / bp.logo_path).unlink(missing_ok=True)
        bp.logo_path = None
        await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─────────── Hoja membretada upload/download ───────────


@router.post(
    "/profile/letterhead",
    response_model=BusinessProfileRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_letterhead(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> BusinessProfileRead:
    """Sube/reemplaza la hoja membretada (PDF o DOCX) que el usuario podrá
    usar como base para contratos hechos desde cero."""
    if file.content_type and file.content_type not in ALLOWED_LETTERHEAD_MIMES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Tipo de hoja membretada no permitido: {file.content_type}. Acepto PDF o DOCX.",
        )
    data = await file.read()
    if len(data) > MAX_LETTERHEAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Hoja membretada demasiado grande (máximo {MAX_LETTERHEAD_BYTES // 1024 // 1024} MB)",
        )

    bp = await _get_or_create_profile(db, current_user)
    user_dir = ASSETS_BASE / str(bp.user_id)
    user_dir.mkdir(parents=True, exist_ok=True)

    ext = ".pdf" if (file.content_type == "application/pdf") else ".docx"
    if bp.letterhead_path:
        old = ASSETS_BASE / bp.letterhead_path
        if old.exists() and old != user_dir / f"letterhead{ext}":
            old.unlink(missing_ok=True)

    rel_path = f"{bp.user_id}/letterhead{ext}"
    (ASSETS_BASE / rel_path).write_bytes(data)
    bp.letterhead_path = rel_path
    bp.letterhead_mime = file.content_type
    await db.commit()
    await db.refresh(bp)
    return BusinessProfileRead.from_model(bp)


@router.get("/profile/letterhead")
async def download_letterhead(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Sirve la hoja membretada."""
    bp = await _get_or_create_profile(db, current_user)
    if not bp.letterhead_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sin hoja membretada cargada")
    path = ASSETS_BASE / bp.letterhead_path
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo no encontrado en disco")
    return Response(
        content=path.read_bytes(),
        media_type=bp.letterhead_mime or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="letterhead{os.path.splitext(bp.letterhead_path)[1]}"',
            "Cache-Control": "private, max-age=600",
        },
    )


@router.delete(
    "/profile/letterhead",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_letterhead(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Elimina la hoja membretada del perfil."""
    bp = await _get_or_create_profile(db, current_user)
    if bp.letterhead_path:
        (ASSETS_BASE / bp.letterhead_path).unlink(missing_ok=True)
        bp.letterhead_path = None
        bp.letterhead_mime = None
        await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/regimenes")
async def list_regimenes() -> dict[str, Any]:
    """Lista de régimenes tributarios válidos para el dropdown del frontend."""
    return {"options": REGIMENES_TRIBUTARIOS}

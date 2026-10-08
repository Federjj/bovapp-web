"""Endpoints del perfil del negocio (datos del usuario).

Hoy single-tenant: opera sobre el BusinessProfile del user default. Cuando
agreguemos auth, se usará el user_id de la sesión vía `get_current_user_id`.
"""
from __future__ import annotations

import logging
import mimetypes
import os
import re
from typing import Annotated, Any, Literal

from annotated_types import MaxLen
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.api.validacion import ruta_con_errores_en_espanol
from bovapp.db import get_db
from bovapp.models import REGIMENES_TRIBUTARIOS, BusinessProfile, User
from bovapp.schemas.texto import MENSAJE_CARACTERES_NO_VALIDOS, tiene_caracteres_de_control
from bovapp.services import object_storage
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.business_assets import (
    assets_key,
    delete_business_asset,
    stream_business_asset,
)
from bovapp.services.preliminares import Emisor

logger = logging.getLogger(__name__)

# Nombre de cada campo tal como lo ve el usuario en "Mi empresa": se usa en los
# mensajes de los 422 ("Cuenta bancaria: máximo 120 caracteres (tiene 154).").
NOMBRES_CAMPOS = {
    "razon_social": "Razón social",
    "ruc": "RUC",
    "giro_negocio": "Giro del negocio",
    "regimen_tributario": "Régimen tributario",
    "direccion": "Dirección",
    "ciudad": "Ciudad",
    "provincia": "Provincia",
    "telefono": "Teléfono",
    "email": "Email",
    "rep_primer_nombre": "Primer nombre del representante",
    "rep_segundo_nombre": "Segundo nombre del representante",
    "rep_tercer_nombre": "Tercer nombre del representante",
    "rep_apellido_paterno": "Apellido paterno del representante",
    "rep_apellido_materno": "Apellido materno del representante",
    "rep_dni": "DNI del representante",
    "rep_cargo": "Cargo del representante",
    "cuenta_bancaria": "Cuenta bancaria",
    "cci": "CCI",
    "file": "Archivo",
}

# Los errores de validación de estas rutas salen como 422 con un texto en
# español en `detail` (ver `bovapp.api.validacion`).
router = APIRouter(route_class=ruta_con_errores_en_espanol(NOMBRES_CAMPOS))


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


def largo_columna(columna: str) -> int:
    """Largo máximo de una columna VARCHAR de `business_profiles` (según el modelo)."""
    largo = BusinessProfile.__table__.c[columna].type.length
    if not largo:
        raise ValueError(f"business_profiles.{columna} no tiene largo máximo")
    return largo


# Campos de "Mi empresa" que también se imprimen como emisor en las
# preliminares de factura (campo del perfil -> campo de `Emisor`; la ciudad
# es el distrito). Ahí el PDF admite menos que la columna.
CAMPOS_DEL_EMISOR = {
    "razon_social": "razon_social",
    "direccion": "direccion",
    "ciudad": "distrito",
    "provincia": "provincia",
}


def tope_preliminar(campo_emisor: str) -> int:
    """Largo máximo de `campo_emisor` en el PDF de la preliminar (modelo `Emisor`)."""
    for regla in Emisor.model_fields[campo_emisor].metadata:
        if isinstance(regla, MaxLen):
            return regla.max_length
    raise ValueError(f"Emisor.{campo_emisor} no tiene largo máximo")


def largo_maximo(campo: str) -> int:
    """Lo que admite el PUT en `campo`.

    El largo de su columna y, si el dato también sale en las preliminares,
    no más de lo que entra en el PDF: así "Mi empresa" no acepta una razón
    social (o dirección, ciudad, provincia) con la que después no se puede
    generar ninguna preliminar. `direccion` es TEXT (sin límite en la base) y
    queda con el tope del PDF.
    """
    topes = []
    largo = getattr(BusinessProfile.__table__.c[campo].type, "length", None)
    if largo:
        topes.append(largo)
    if campo in CAMPOS_DEL_EMISOR:
        topes.append(tope_preliminar(CAMPOS_DEL_EMISOR[campo]))
    if not topes:
        raise ValueError(f"business_profiles.{campo} no tiene largo máximo")
    return min(topes)


def _texto(campo: str) -> Any:
    largo = largo_maximo(campo)
    return Field(default=None, max_length=largo, description=f"Hasta {largo} caracteres.")


def _digitos_exactos(valor: str | None, nombre: str, cantidad: int) -> str | None:
    """`valor` (ya sin espacios en los extremos) debe tener `cantidad` dígitos."""
    if valor is None:
        return None
    if not re.fullmatch(r"[0-9]+", valor):
        raise ValueError(f"{nombre} solo lleva números ({cantidad} dígitos)")
    if len(valor) != cantidad:
        raise ValueError(f"{nombre} debe tener {cantidad} dígitos (tiene {len(valor)})")
    return valor


def normalizar_cci(texto: str | None) -> str | None:
    """CCI (Código de Cuenta Interbancario): 20 dígitos; se guardan solo los dígitos.

    Acepta espacios y guiones entre los dígitos ("002-191-123456789012-34").
    Vacío o solo espacios -> None (borra el CCI). Algo escrito sin ningún
    dígito ("---") es un error, no un borrado. Cuenta los DÍGITOS, no los
    caracteres: "099-100-000123456789" (20 caracteres con dos guiones) tiene
    18 dígitos y no es un CCI válido.
    """
    if texto is None or not texto.strip():
        return None
    limpio = re.sub(r"[\s-]+", "", texto)
    if not re.fullmatch(r"[0-9]+", limpio):
        raise ValueError("El CCI solo lleva números (20 dígitos), con o sin espacios o guiones")
    if len(limpio) != 20:
        raise ValueError(f"El CCI debe tener 20 dígitos (tiene {len(limpio)})")
    return limpio


class BusinessProfileUpdate(BaseModel):
    """Body del PUT. Todos los campos opcionales (parche parcial).

    - Los textos se guardan sin espacios en los extremos; vacío (o solo
      espacios) = null (borra el valor).
    - Cada texto admite como máximo el largo de su columna y, si también se
      imprime en las preliminares (razón social, dirección, ciudad y
      provincia), lo que entra en el PDF (`largo_maximo`): un dato más largo
      da 422 con un mensaje claro en vez del 500 de la base.
    - Ningún texto puede traer el carácter nulo ni otros caracteres de control
      (PostgreSQL no guarda el nulo: era otro 500).
    - `ruc`: 11 dígitos; `rep_dni`: 8 dígitos; `cci`: 20 dígitos, acepta
      espacios y guiones y se guarda solo con los dígitos.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    razon_social: str | None = _texto("razon_social")
    ruc: str | None = Field(default=None, description="11 dígitos.")
    giro_negocio: str | None = _texto("giro_negocio")
    regimen_tributario: Literal["NRUS", "RER", "MYPE", "General", "Otro"] | None = None
    direccion: str | None = _texto("direccion")
    ciudad: str | None = _texto("ciudad")
    provincia: str | None = _texto("provincia")
    telefono: str | None = _texto("telefono")
    email: str | None = _texto("email")
    rep_primer_nombre: str | None = _texto("rep_primer_nombre")
    rep_segundo_nombre: str | None = _texto("rep_segundo_nombre")
    rep_tercer_nombre: str | None = _texto("rep_tercer_nombre")
    rep_apellido_paterno: str | None = _texto("rep_apellido_paterno")
    rep_apellido_materno: str | None = _texto("rep_apellido_materno")
    rep_dni: str | None = Field(default=None, description="8 dígitos.")
    rep_cargo: str | None = _texto("rep_cargo")
    cuenta_bancaria: str | None = _texto("cuenta_bancaria")
    cci: str | None = Field(
        default=None,
        description="20 dígitos; acepta espacios y guiones y se guarda solo con los dígitos.",
    )

    @field_validator("*", mode="before")
    @classmethod
    def _vacio_a_nulo(cls, valor: Any) -> Any:
        if isinstance(valor, str) and not valor.strip():
            return None
        return valor

    @field_validator("*")
    @classmethod
    def _sin_caracteres_de_control(cls, valor: Any, info: ValidationInfo) -> Any:
        if isinstance(valor, str) and tiene_caracteres_de_control(valor):
            nombre = NOMBRES_CAMPOS.get(info.field_name or "", info.field_name)
            raise ValueError(f"{nombre}: {MENSAJE_CARACTERES_NO_VALIDOS}")
        return valor

    @field_validator("ruc")
    @classmethod
    def _ruc_valido(cls, valor: str | None) -> str | None:
        return _digitos_exactos(valor, "El RUC", 11)

    @field_validator("rep_dni")
    @classmethod
    def _dni_valido(cls, valor: str | None) -> str | None:
        return _digitos_exactos(valor, "El DNI", 8)

    @field_validator("cci")
    @classmethod
    def _cci_valido(cls, valor: str | None) -> str | None:
        return normalizar_cci(valor)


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

    # Determinar extensión: del filename o del MIME
    ext = (
        os.path.splitext(file.filename or "")[1].lower()
        or mimetypes.guess_extension(file.content_type or "") or ".bin"
    )

    rel_path = f"{bp.user_id}/logo{ext}"

    # Si había logo anterior con OTRA extensión, borrarlo para no acumular.
    if bp.logo_path and bp.logo_path != rel_path:
        try:
            await delete_business_asset(bp.logo_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("No pude borrar logo anterior %s: %s", bp.logo_path, exc)

    await object_storage.put_bytes(
        assets_key(rel_path),
        data,
        content_type=file.content_type or "application/octet-stream",
    )
    bp.logo_path = rel_path
    await db.commit()
    await db.refresh(bp)
    return BusinessProfileRead.from_model(bp)


@router.get("/profile/logo")
async def download_logo(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Sirve el logo de la empresa (stream desde el object storage)."""
    bp = await _get_or_create_profile(db, current_user)
    if not bp.logo_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sin logo cargado")
    mime, _ = mimetypes.guess_type(bp.logo_path)
    try:
        chunks = await stream_business_asset(bp.logo_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Archivo del logo no encontrado"
        ) from exc
    return StreamingResponse(
        chunks,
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
):
    """Elimina el logo del perfil."""
    from fastapi import Response

    bp = await _get_or_create_profile(db, current_user)
    if bp.logo_path:
        try:
            await delete_business_asset(bp.logo_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("No pude borrar el logo %s: %s", bp.logo_path, exc)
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

    ext = ".pdf" if (file.content_type == "application/pdf") else ".docx"
    rel_path = f"{bp.user_id}/letterhead{ext}"

    if bp.letterhead_path and bp.letterhead_path != rel_path:
        try:
            await delete_business_asset(bp.letterhead_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "No pude borrar letterhead anterior %s: %s", bp.letterhead_path, exc
            )

    await object_storage.put_bytes(
        assets_key(rel_path),
        data,
        content_type=file.content_type or "application/octet-stream",
    )
    bp.letterhead_path = rel_path
    bp.letterhead_mime = file.content_type
    await db.commit()
    await db.refresh(bp)
    return BusinessProfileRead.from_model(bp)


@router.get("/profile/letterhead")
async def download_letterhead(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Sirve la hoja membretada (stream desde object storage)."""
    bp = await _get_or_create_profile(db, current_user)
    if not bp.letterhead_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sin hoja membretada cargada")
    try:
        chunks = await stream_business_asset(bp.letterhead_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Archivo no encontrado"
        ) from exc
    return StreamingResponse(
        chunks,
        media_type=bp.letterhead_mime or "application/octet-stream",
        headers={
            "Content-Disposition": (
                f'attachment; filename="letterhead{os.path.splitext(bp.letterhead_path)[1]}"'
            ),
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
):
    """Elimina la hoja membretada del perfil."""
    from fastapi import Response

    bp = await _get_or_create_profile(db, current_user)
    if bp.letterhead_path:
        try:
            await delete_business_asset(bp.letterhead_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "No pude borrar letterhead %s: %s", bp.letterhead_path, exc
            )
        bp.letterhead_path = None
        bp.letterhead_mime = None
        await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/regimenes")
async def list_regimenes() -> dict[str, Any]:
    """Lista de régimenes tributarios válidos para el dropdown del frontend."""
    return {"options": REGIMENES_TRIBUTARIOS}

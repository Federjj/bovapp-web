import io
import zipfile
from datetime import date
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.api.http_utils import content_disposition
from bovapp.db import get_db
from bovapp.models import Bus, User
from bovapp.services.auth import get_current_user
from bovapp.services.excel_report import generate_year_report
from bovapp.services.timezone import today_lima

router = APIRouter()

XLSM_MIME = "application/vnd.ms-excel.sheet.macroEnabled.12"
ZIP_MIME = "application/zip"


def _parse_bus_ids_csv(raw: str) -> list[int]:
    try:
        ids = [int(x.strip()) for x in raw.split(",") if x.strip()]
    except ValueError as e:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "bus_ids debe ser CSV de enteros"
        ) from e
    if not ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Pasa al menos un bus")
    return ids


def _disposition(filename: str) -> str:
    # Delegamos en el helper compartido (RFC 6266): fallback ASCII + filename*
    # UTF-8. Antes interpolaba el nombre crudo en filename="..." → 500 si el
    # nombre tenía acentos en NFD (header latin-1 no los codifica).
    return content_disposition(filename)


async def _ensure_user_owns(db: AsyncSession, user_id, bus_id: int) -> None:
    """Levanta 404 si el bus no pertenece al user. Usado antes de generar reportes."""
    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Bus {bus_id} no encontrado")


@router.get("/download")
async def download_yearly_report(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int = Query(..., gt=0),
    year: int = Query(default_factory=lambda: today_lima().year, ge=2000, le=2100),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Genera y devuelve el informe anual en .xlsm para un bus específico."""
    await _ensure_user_owns(db, current_user.id, bus_id)
    try:
        content, filename = await generate_year_report(db, bus_id, year)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    return Response(
        content=content,
        media_type=XLSM_MIME,
        headers={"Content-Disposition": _disposition(filename)},
    )


@router.get("/download-zip")
async def download_yearly_zip(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_ids: str = Query(..., description="CSV de IDs de buses"),
    year: int = Query(default_factory=lambda: today_lima().year, ge=2000, le=2100),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Genera un .xlsm por cada bus pedido y los devuelve en un .zip."""
    ids = _parse_bus_ids_csv(bus_ids)
    # Validar ownership de TODOS los buses antes de empezar a generar
    for bus_id in ids:
        await _ensure_user_owns(db, current_user.id, bus_id)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for bus_id in ids:
            try:
                content, filename = await generate_year_report(db, bus_id, year)
            except ValueError as exc:
                raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
            zf.writestr(filename, content)
    buf.seek(0)

    zip_name = f"{year} REPORTES ({len(ids)} buses).zip"
    return Response(
        content=buf.getvalue(),
        media_type=ZIP_MIME,
        headers={"Content-Disposition": _disposition(zip_name)},
    )

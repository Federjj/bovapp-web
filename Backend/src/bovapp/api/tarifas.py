from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, DailyRecord, Tarifa, User
from bovapp.schemas.tarifa import (
    TarifaChangeRequest,
    TarifaChangeResponse,
    TarifaCreate,
    TarifaRead,
    TarifaUpdate,
)
from bovapp.services.auth import get_current_user, require_csrf

INFINITY = date(2100, 12, 31)

router = APIRouter()


async def _user_owns_bus(db: AsyncSession, user_id, bus_id: int) -> Bus | None:
    """Devuelve el Bus solo si pertenece al user, sino None."""
    bus = await db.get(Bus, bus_id)
    return bus if bus is not None and bus.user_id == user_id else None


@router.get("", response_model=list[TarifaRead])
async def list_tarifas(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[Tarifa]:
    stmt = (
        select(Tarifa)
        .where(Tarifa.user_id == current_user.id)
        .order_by(Tarifa.bus_id, Tarifa.fecha_inicio.desc())
    )
    if bus_id is not None:
        stmt = stmt.where(Tarifa.bus_id == bus_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post(
    "",
    response_model=TarifaRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_tarifa(
    payload: TarifaCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Tarifa:
    if not await _user_owns_bus(db, current_user.id, payload.bus_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    if payload.fecha_fin and payload.fecha_fin < payload.fecha_inicio:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    tarifa = Tarifa(user_id=current_user.id, **payload.model_dump())
    db.add(tarifa)
    await db.commit()
    await db.refresh(tarifa)
    return tarifa


@router.get("/{tarifa_id}", response_model=TarifaRead)
async def get_tarifa(
    tarifa_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Tarifa:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None or tarifa.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    return tarifa


@router.patch(
    "/{tarifa_id}",
    response_model=TarifaRead,
    dependencies=[Depends(require_csrf)],
)
async def update_tarifa(
    tarifa_id: int,
    payload: TarifaUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Tarifa:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None or tarifa.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tarifa, field, value)
    if tarifa.fecha_fin and tarifa.fecha_fin < tarifa.fecha_inicio:
        await db.rollback()
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    await db.commit()
    await db.refresh(tarifa)
    return tarifa


@router.delete(
    "/{tarifa_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_tarifa(
    tarifa_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None or tarifa.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    await db.delete(tarifa)
    await db.commit()


@router.post(
    "/change",
    response_model=TarifaChangeResponse,
    dependencies=[Depends(require_csrf)],
)
async def change_tarifa(
    payload: TarifaChangeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> TarifaChangeResponse:
    """Aplica una nueva tarifa al rango [fecha_inicio, fecha_fin or indefinido]."""
    if not await _user_owns_bus(db, current_user.id, payload.bus_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    n_inicio = payload.fecha_inicio
    n_fin = payload.fecha_fin
    if n_fin is not None and n_fin < n_inicio:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    n_fin_eff = n_fin if n_fin is not None else INFINITY

    stmt = (
        select(Tarifa)
        .where(Tarifa.user_id == current_user.id)
        .where(Tarifa.bus_id == payload.bus_id)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= n_inicio))
    )
    if n_fin is not None:
        stmt = stmt.where(Tarifa.fecha_inicio <= n_fin)
    overlapping = list((await db.execute(stmt)).scalars().all())

    modified = 0
    deleted = 0
    to_add: list[Tarifa] = []

    for t in overlapping:
        t_inicio = t.fecha_inicio
        t_fin_eff = t.fecha_fin if t.fecha_fin is not None else INFINITY

        starts_inside = t_inicio >= n_inicio
        ends_inside = t_fin_eff <= n_fin_eff

        if starts_inside and ends_inside:
            await db.delete(t)
            deleted += 1
        elif not starts_inside and ends_inside:
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
        elif starts_inside and not ends_inside:
            assert n_fin is not None
            t.fecha_inicio = n_fin + timedelta(days=1)
            modified += 1
        else:
            assert n_fin is not None
            original_fin = t.fecha_fin
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
            to_add.append(
                Tarifa(
                    user_id=current_user.id,
                    bus_id=t.bus_id,
                    valor=t.valor,
                    fecha_inicio=n_fin + timedelta(days=1),
                    fecha_fin=original_fin,
                )
            )

    new_tarifa = Tarifa(
        user_id=current_user.id,
        bus_id=payload.bus_id,
        valor=payload.nuevo_valor,
        fecha_inicio=n_inicio,
        fecha_fin=n_fin,
    )
    db.add(new_tarifa)
    for t in to_add:
        db.add(t)
    await db.flush()

    records_stmt = (
        select(DailyRecord)
        .where(DailyRecord.user_id == current_user.id)
        .where(DailyRecord.bus_id == payload.bus_id)
        .where(DailyRecord.fecha >= n_inicio)
    )
    if n_fin is not None:
        records_stmt = records_stmt.where(DailyRecord.fecha <= n_fin)
    records = list((await db.execute(records_stmt)).scalars().all())
    affected = 0
    for r in records:
        r.tarifa_aplicada_id = new_tarifa.id
        affected += 1

    await db.commit()
    await db.refresh(new_tarifa)

    return TarifaChangeResponse(
        tarifa=TarifaRead.model_validate(new_tarifa),
        affected_records=affected,
        modified_tarifas=modified,
        deleted_tarifas=deleted,
    )

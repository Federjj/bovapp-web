from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, DailyRecord, Tarifa
from bovapp.schemas.tarifa import (
    TarifaChangeRequest,
    TarifaChangeResponse,
    TarifaCreate,
    TarifaRead,
    TarifaUpdate,
)

# Centinela "indefinido" — para comparar fechas cuando fecha_fin es None
INFINITY = date(2100, 12, 31)

router = APIRouter()


@router.get("", response_model=list[TarifaRead])
async def list_tarifas(
    bus_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[Tarifa]:
    stmt = select(Tarifa).order_by(Tarifa.bus_id, Tarifa.fecha_inicio.desc())
    if bus_id is not None:
        stmt = stmt.where(Tarifa.bus_id == bus_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post("", response_model=TarifaRead, status_code=status.HTTP_201_CREATED)
async def create_tarifa(payload: TarifaCreate, db: AsyncSession = Depends(get_db)) -> Tarifa:
    bus = await db.get(Bus, payload.bus_id)
    if bus is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    if payload.fecha_fin and payload.fecha_fin < payload.fecha_inicio:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    tarifa = Tarifa(**payload.model_dump())
    db.add(tarifa)
    await db.commit()
    await db.refresh(tarifa)
    return tarifa


@router.get("/{tarifa_id}", response_model=TarifaRead)
async def get_tarifa(tarifa_id: int, db: AsyncSession = Depends(get_db)) -> Tarifa:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    return tarifa


@router.patch("/{tarifa_id}", response_model=TarifaRead)
async def update_tarifa(
    tarifa_id: int, payload: TarifaUpdate, db: AsyncSession = Depends(get_db)
) -> Tarifa:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None:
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


@router.delete("/{tarifa_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tarifa(tarifa_id: int, db: AsyncSession = Depends(get_db)) -> None:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    await db.delete(tarifa)
    await db.commit()


@router.post("/change", response_model=TarifaChangeResponse)
async def change_tarifa(
    payload: TarifaChangeRequest, db: AsyncSession = Depends(get_db)
) -> TarifaChangeResponse:
    """Aplica una nueva tarifa al rango [fecha_inicio, fecha_fin or indefinido].

    - Ajusta tarifas existentes que se solapan (recorta, divide o elimina).
    - Reasigna `tarifa_aplicada_id` de los DailyRecord ya marcados en el rango.
    """
    bus = await db.get(Bus, payload.bus_id)
    if bus is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    n_inicio = payload.fecha_inicio
    n_fin = payload.fecha_fin
    if n_fin is not None and n_fin < n_inicio:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    n_fin_eff = n_fin if n_fin is not None else INFINITY

    # Tarifas que se solapan con [n_inicio, n_fin_eff]
    stmt = (
        select(Tarifa)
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
            # T totalmente contenida en N → eliminar
            await db.delete(t)
            deleted += 1
        elif not starts_inside and ends_inside:
            # T arranca antes, termina dentro → recortar fin de T
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
        elif starts_inside and not ends_inside:
            # T arranca dentro, termina después → recortar inicio de T
            # (solo posible si n_fin no es None — si N es indefinida, t_fin_eff <= INFINITY = ends_inside)
            assert n_fin is not None
            t.fecha_inicio = n_fin + timedelta(days=1)
            modified += 1
        else:
            # N totalmente contenida en T → dividir T en dos
            assert n_fin is not None  # mismo motivo
            original_fin = t.fecha_fin
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
            to_add.append(
                Tarifa(
                    bus_id=t.bus_id,
                    valor=t.valor,
                    fecha_inicio=n_fin + timedelta(days=1),
                    fecha_fin=original_fin,
                )
            )

    new_tarifa = Tarifa(
        bus_id=payload.bus_id,
        valor=payload.nuevo_valor,
        fecha_inicio=n_inicio,
        fecha_fin=n_fin,
    )
    db.add(new_tarifa)
    for t in to_add:
        db.add(t)
    await db.flush()

    # Reasignar tarifa_aplicada_id de los DailyRecord del bus dentro del rango
    records_stmt = (
        select(DailyRecord)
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

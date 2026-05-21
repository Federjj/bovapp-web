from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, DailyRecord, Tarifa, User
from bovapp.schemas.daily_record import DailyRecordCreate, DailyRecordRead, DailyRecordUpdate
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


@router.get("", response_model=list[DailyRecordRead])
async def list_records(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int | None = Query(None),
    desde: date | None = Query(None),
    hasta: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[DailyRecord]:
    stmt = (
        select(DailyRecord)
        .where(DailyRecord.user_id == current_user.id)
        .order_by(DailyRecord.fecha.desc())
    )
    if bus_id is not None:
        stmt = stmt.where(DailyRecord.bus_id == bus_id)
    if desde is not None:
        stmt = stmt.where(DailyRecord.fecha >= desde)
    if hasta is not None:
        stmt = stmt.where(DailyRecord.fecha <= hasta)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post(
    "",
    response_model=DailyRecordRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_record(
    payload: DailyRecordCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DailyRecord:
    bus = await db.get(Bus, payload.bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    if payload.tarifa_aplicada_id is not None:
        tarifa = await db.get(Tarifa, payload.tarifa_aplicada_id)
        if (
            tarifa is None
            or tarifa.user_id != current_user.id
            or tarifa.bus_id != payload.bus_id
        ):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Tarifa inválida")
    record = DailyRecord(user_id=current_user.id, **payload.model_dump())
    db.add(record)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ya existe un registro para ese bus y fecha"
        ) from exc
    await db.refresh(record)
    return record


@router.get("/{record_id}", response_model=DailyRecordRead)
async def get_record(
    record_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DailyRecord:
    record = await db.get(DailyRecord, record_id)
    if record is None or record.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Registro no encontrado")
    return record


@router.patch(
    "/{record_id}",
    response_model=DailyRecordRead,
    dependencies=[Depends(require_csrf)],
)
async def update_record(
    record_id: int,
    payload: DailyRecordUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DailyRecord:
    record = await db.get(DailyRecord, record_id)
    if record is None or record.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Registro no encontrado")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    await db.commit()
    await db.refresh(record)
    return record


@router.delete(
    "/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_record(
    record_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    record = await db.get(DailyRecord, record_id)
    if record is None or record.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Registro no encontrado")
    await db.delete(record)
    await db.commit()
